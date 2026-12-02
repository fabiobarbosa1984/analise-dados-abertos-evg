"""
Proteção HTTP do painel, dentro do próprio processo (middleware ASGI do ``st.App`` em ``bi/servidor.py``).

Faz o papel que seria de um proxy reverso, para o painel rodar num **único contêiner**:

- **cabeçalhos de segurança** em toda resposta: CSP, anti-clickjacking, ``nosniff``, ``Referrer-Policy``,
  ``Permissions-Policy``, COOP/CORP e, com HTTPS, HSTS;
- **métodos** limitados aos que o Streamlit usa (outros: 405); **corpo** de no máximo 1 MB (413);
- **limite por IP**: requisições por segundo (com rajada), conexões WebSocket simultâneas e tentativas de senha
  erradas por minuto (429);
- API experimental de agentes do Streamlit bloqueada (404);
- **senha opcional** (autenticação básica): arquivo de usuários com *hash* PBKDF2-SHA256 (``BI_EVG_USUARIOS``).
  Inclua um usuário com ``python bi/protecao_http.py <usuário>``. Sem o arquivo, não há senha.

Funções e classe puras, sem Streamlit; testadas em ``tests/test_seguranca.py``.
"""
from __future__ import annotations

import base64
import binascii
import getpass
import hashlib
import hmac
import logging
import os
import secrets
import sys
import threading
import time
from collections import defaultdict, deque
from pathlib import Path

log = logging.getLogger("bi_evg.protecao")     # recusas (401, 404, 405, 413, 429) vão para o log do contêiner

#: Política de conteúdo. ``'unsafe-inline'``/``'unsafe-eval'`` são exigência do Streamlit (scripts e estilos em
#: linha) e do Vega (expressões compiladas com ``new Function``); ver docs/SEGURANCA.md §4.3.
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; worker-src 'self' blob:; "
       "frame-src 'self'; frame-ancestors 'self'; object-src 'none'; base-uri 'self'; form-action 'self'")
CABECALHOS = {
    "content-security-policy": CSP,
    "x-frame-options": "SAMEORIGIN",
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "permissions-policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()",
    "cross-origin-opener-policy": "same-origin",
    "cross-origin-resource-policy": "same-origin",
}
HSTS = "max-age=31536000; includeSubDomains"
METODOS = {"GET", "HEAD", "POST", "OPTIONS"}
CORPO_MAXIMO = 1024 * 1024                 # bytes
TAXA, RAJADA = 30.0, 200                   # requisições/s por IP (balde de fichas)
WEBSOCKETS_POR_IP = 40
SENHAS_ERRADAS_POR_MINUTO = 10
LIVRES_DE_SENHA = ("/_stcore/health", "/_stcore/script-health-check")   # verificação de saúde do contêiner
BLOQUEADOS = ("/_stcore/agent",)
ITERACOES = 600_000                        # PBKDF2-SHA256 (recomendação OWASP)
VALIDADE_SESSAO = 600                      # s em que uma credencial já conferida não é recalculada


# ----------------------------------------------------------------------------- senhas
def gerar_hash(senha: str, iteracoes: int = ITERACOES, sal: bytes | None = None) -> str:
    """``pbkdf2_sha256$<iterações>$<sal base64>$<hash base64>``."""
    sal = sal or secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), sal, iteracoes)
    return f"pbkdf2_sha256${iteracoes}${base64.b64encode(sal).decode()}${base64.b64encode(dk).decode()}"


def conferir_hash(senha: str, guardado: str) -> bool:
    """Compara em tempo constante; formato inválido é simplesmente recusado."""
    try:
        algoritmo, iteracoes, sal, esperado = guardado.split("$")
        if algoritmo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), base64.b64decode(sal), int(iteracoes))
        return hmac.compare_digest(dk, base64.b64decode(esperado))
    except (ValueError, binascii.Error):
        return False


def ler_usuarios(arquivo: Path | None) -> dict[str, str]:
    """Arquivo ``usuário:hash`` (uma linha por usuário; ``#`` comenta). Ausente ou vazio → sem senha."""
    if not arquivo or not arquivo.is_file():
        return {}
    usuarios = {}
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if linha and not linha.startswith("#") and ":" in linha:
            nome, h = linha.split(":", 1)
            usuarios[nome.strip()] = h.strip()
    return usuarios


# ----------------------------------------------------------------------------- limites por IP
class Balde:
    """Balde de fichas por chave: ``taxa`` fichas/s, até ``capacidade``."""

    def __init__(self, taxa: float, capacidade: int):
        self.taxa, self.capacidade = taxa, capacidade
        self._estado: dict[str, tuple[float, float]] = {}
        self._trava = threading.Lock()

    def permitir(self, chave: str, agora: float | None = None) -> bool:
        agora = time.monotonic() if agora is None else agora
        with self._trava:
            fichas, antes = self._estado.get(chave, (float(self.capacidade), agora))
            fichas = min(self.capacidade, fichas + (agora - antes) * self.taxa)
            ok = fichas >= 1
            self._estado[chave] = (fichas - 1 if ok else fichas, agora)
            if len(self._estado) > 50_000:            # não deixa a tabela crescer sem fim
                self._estado = {k: v for k, v in self._estado.items() if agora - v[1] < 60}
            return ok


class Janela:
    """Conta eventos por chave numa janela deslizante de ``segundos``."""

    def __init__(self, limite: int, segundos: float = 60):
        self.limite, self.segundos = limite, segundos
        self._eventos: dict[str, deque] = defaultdict(deque)
        self._trava = threading.Lock()

    def excedido(self, chave: str, agora: float | None = None) -> bool:
        agora = time.monotonic() if agora is None else agora
        with self._trava:
            fila = self._eventos[chave]
            while fila and agora - fila[0] > self.segundos:
                fila.popleft()
            return len(fila) >= self.limite

    def registrar(self, chave: str, agora: float | None = None) -> None:
        with self._trava:
            self._eventos[chave].append(time.monotonic() if agora is None else agora)


# ----------------------------------------------------------------------------- middleware
async def _responder(send, status: int, texto: str, extras: dict[str, str] | None = None) -> None:
    corpo = texto.encode("utf-8")
    cab = {**CABECALHOS, "content-type": "text/plain; charset=utf-8", "content-length": str(len(corpo)),
           **(extras or {})}
    await send({"type": "http.response.start", "status": status,
                "headers": [(k.encode(), v.encode()) for k, v in cab.items()]})
    await send({"type": "http.response.body", "body": corpo})


class ProtecaoHTTP:
    """Middleware ASGI. ``usuarios`` (opcional) vem de :func:`ler_usuarios`; ``https`` liga o HSTS."""

    def __init__(self, app, usuarios: dict[str, str] | None = None, https: bool = False):
        self.app = app
        self.usuarios = usuarios or {}
        self.cabecalhos = [(k.encode(), v.encode()) for k, v in CABECALHOS.items()]
        if https:
            self.cabecalhos.append((b"strict-transport-security", HSTS.encode()))
        self.balde = Balde(TAXA, RAJADA)
        self.erros_senha = Janela(SENHAS_ERRADAS_POR_MINUTO)
        self.websockets: dict[str, int] = defaultdict(int)
        self._conferidas: dict[str, float] = {}          # sha256 da credencial → validade
        self._trava = threading.Lock()

    # --- autenticação
    def _autorizado(self, scope) -> bool:
        if not self.usuarios or scope["path"].startswith(LIVRES_DE_SENHA):
            return True
        valor = dict(scope.get("headers") or []).get(b"authorization", b"")
        if not valor.lower().startswith(b"basic "):
            return False
        chave = hashlib.sha256(valor).hexdigest()
        agora = time.monotonic()
        with self._trava:
            if self._conferidas.get(chave, 0) > agora:
                return True
        try:
            usuario, _, senha = base64.b64decode(valor[6:].strip(), validate=True).decode("utf-8").partition(":")
        except (ValueError, binascii.Error):
            return False
        guardado = self.usuarios.get(usuario)
        if guardado is None:
            conferir_hash(senha, gerar_hash("x", sal=b"0" * 16))   # mesmo custo: não revela se o usuário existe
            return False
        if not conferir_hash(senha, guardado):
            return False
        with self._trava:
            self._conferidas = {k: v for k, v in self._conferidas.items() if v > agora}
            self._conferidas[chave] = agora + VALIDADE_SESSAO
        return True

    # --- ASGI
    async def __call__(self, scope, receive, send):
        tipo = scope["type"]
        if tipo not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        ip = (scope.get("client") or ("?", 0))[0]
        caminho = scope.get("path", "")

        if tipo == "http":
            def recusa(status, texto, extras=None):
                log.warning("recusado %s %s %s %s", status, ip, scope["method"], caminho[:200])
                return _responder(send, status, texto, extras)
            if scope["method"] not in METODOS:
                return await recusa(405, "Método não permitido.\n")
            if caminho.startswith(BLOQUEADOS):
                return await recusa(404, "Não encontrado.\n")
            if not self.balde.permitir(ip):
                return await recusa(429, "Muitas requisições. Aguarde alguns segundos.\n")
            if self.erros_senha.excedido(ip):
                return await recusa(429, "Muitas tentativas de senha. Aguarde um minuto.\n")
            if not self._autorizado(scope):
                if b"authorization" in dict(scope.get("headers") or []):   # sem credencial é só o 1º pedido
                    self.erros_senha.registrar(ip)
                return await recusa(401, "Acesso restrito.\n",
                                    {"www-authenticate": 'Basic realm="BI EVG", charset="UTF-8"'})
            tamanho = dict(scope.get("headers") or []).get(b"content-length", b"0")
            if not tamanho.isdigit() or int(tamanho) > CORPO_MAXIMO:
                return await recusa(413, "Requisição grande demais.\n")
            return await self.app(scope, self._receber_limitado(receive), self._enviar_com_cabecalhos(send))

        # websocket: mesmas regras de acesso, mais o teto de conexões simultâneas por IP
        if (caminho.startswith(BLOQUEADOS) or not self.balde.permitir(ip) or self.erros_senha.excedido(ip)
                or not self._autorizado(scope)):
            log.warning("recusado websocket %s %s", ip, caminho[:200])
            return await send({"type": "websocket.close", "code": 1008})
        with self._trava:
            lotado = self.websockets[ip] >= WEBSOCKETS_POR_IP
            if not lotado:
                self.websockets[ip] += 1
        if lotado:
            log.warning("recusado websocket (conexões demais) %s", ip)
            return await send({"type": "websocket.close", "code": 1008})
        try:
            return await self.app(scope, receive, send)
        finally:
            with self._trava:
                self.websockets[ip] -= 1
                if self.websockets[ip] <= 0:
                    del self.websockets[ip]

    def _receber_limitado(self, receive):
        lidos = 0

        async def receber():
            nonlocal lidos
            msg = await receive()
            if msg["type"] == "http.request":
                lidos += len(msg.get("body", b""))
                if lidos > CORPO_MAXIMO:              # corpo sem content-length (chunked) maior que o teto
                    return {"type": "http.disconnect"}
            return msg
        return receber

    def _enviar_com_cabecalhos(self, send):
        async def enviar(msg):
            if msg["type"] == "http.response.start":
                existentes = {k.lower() for k, _ in msg.get("headers", [])}
                msg = {**msg, "headers": [*[(k, v) for k, v in msg.get("headers", []) if k.lower() != b"server"],
                                          *[(k, v) for k, v in self.cabecalhos if k not in existentes]]}
            await send(msg)
        return enviar


def configurada(app) -> ProtecaoHTTP:
    """Middleware com a configuração do ambiente (``BI_EVG_USUARIOS``, certificado do Streamlit)."""
    arq = os.environ.get("BI_EVG_USUARIOS")
    https = bool(os.environ.get("STREAMLIT_SERVER_SSL_CERT_FILE") or os.environ.get("BI_EVG_HTTPS") == "1")
    return ProtecaoHTTP(app, ler_usuarios(Path(arq)) if arq else {}, https=https)


def gravar_usuario(arquivo: Path, usuario: str, senha: str) -> None:
    """Inclui ou troca a senha de ``usuario`` no arquivo (permissão só do dono; gravação atômica)."""
    usuario = usuario.strip()
    if not usuario or not all(c.isalnum() or c in "._-" for c in usuario):
        raise ValueError("Usuário: só letras, números, ponto, hífen e sublinhado.")
    if len(senha) < 12:
        raise ValueError("Use uma senha com pelo menos 12 caracteres.")
    linhas = []
    if arquivo.is_file():
        linhas = [lin for lin in arquivo.read_text(encoding="utf-8").splitlines()
                  if lin.split(":", 1)[0].strip() != usuario]
    linhas.append(f"{usuario}:{gerar_hash(senha)}")
    tmp = arquivo.with_name(arquivo.name + ".tmp")
    tmp.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, arquivo)


if __name__ == "__main__":       # python bi/protecao_http.py <usuário>   (grava em BI_EVG_USUARIOS)
    if len(sys.argv) != 2 or not os.environ.get("BI_EVG_USUARIOS"):
        raise SystemExit("uso: python bi/protecao_http.py <usuário>   (com BI_EVG_USUARIOS apontando o arquivo; "
                         "no contêiner já aponta para /config/usuarios.txt)")
    senha = getpass.getpass("Senha (mínimo de 12 caracteres): ")
    if senha != getpass.getpass("Repita a senha: "):
        raise SystemExit("As senhas não conferem.")
    try:
        gravar_usuario(Path(os.environ["BI_EVG_USUARIOS"]), sys.argv[1], senha)
    except ValueError as e:
        raise SystemExit(str(e)) from None
    print(f"Usuário {sys.argv[1].strip()} gravado. Reinicie o painel para valer.")
