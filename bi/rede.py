"""
Acesso à internet do pipeline: ponto ÚNICO por onde o projeto baixa dados (o painel não acessa a rede).

Controles aplicados a todo download:

- **só HTTPS**, com verificação de certificado (contexto padrão do sistema), e **só domínios ``.gov.br``**
  (todas as fontes são oficiais: EVG/Enap, IBGE, INEP, CGU/Portal da Transparência). A regra vale também para
  cada **redirecionamento**: um 302 para fora da lista é recusado;
- sem os tratadores ``file:``, ``ftp:`` e ``data:`` do ``urllib`` (o "abridor" só conhece HTTPS);
- **tempo limite** em toda conexão e **tamanho máximo** em toda leitura (protege disco e memória contra um
  servidor que responda além do esperado);
- extração de ZIP **membro a membro**, com nome conferido pelo chamador, tamanho máximo e taxa de compressão
  máxima (proteção contra "zip bomb"); nada é extraído com o caminho que vem dentro do ZIP.

O conteúdo baixado é tratado como não confiável: é lido só pelo DuckDB/pandas e nunca executado.
"""
from __future__ import annotations

import os
import shutil
import ssl
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

#: Domínios aceitos (sufixo). Para acrescentar uma fonte fora do gov.br, inclua aqui e documente em docs/SEGURANCA.md §9.
DOMINIOS_PERMITIDOS = (".gov.br",)
USER_AGENT = "bi-evg/1.0 (painel de dados abertos)"
MB = 1024 * 1024
#: Taxa de compressão acima da qual um membro de ZIP é recusado (CSVs reais ficam entre 3 e 15).
TAXA_COMPRESSAO_MAX = 200


class ErroRede(RuntimeError):
    """URL fora da política, resposta grande demais ou ZIP suspeito."""


def validar_url(url: str) -> str:
    """
    Devolve a própria URL se ela obedece à política (HTTPS, domínio permitido, sem usuário/senha, porta 443).

    >>> validar_url("https://servicodados.ibge.gov.br/api/v1/x")
    'https://servicodados.ibge.gov.br/api/v1/x'
    """
    partes = urlsplit(url)
    host = (partes.hostname or "").lower().rstrip(".")
    if partes.scheme != "https":
        raise ErroRede(f"esquema não permitido (só https): {url!r}")
    if partes.username or partes.password:
        raise ErroRede(f"URL com credenciais não é permitida: {partes.hostname!r}")
    if partes.port not in (None, 443):
        raise ErroRede(f"porta não permitida: {partes.port}")
    if not any(host == d.lstrip(".") or host.endswith(d) for d in DOMINIOS_PERMITIDOS):
        raise ErroRede(f"domínio fora da lista permitida: {host!r}")
    return url


class _Redirecionamento(urllib.request.HTTPRedirectHandler):
    """Segue redirecionamentos só para destinos que também obedecem à política."""

    max_redirections = 5

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validar_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _abridor() -> urllib.request.OpenerDirector:
    abridor = urllib.request.OpenerDirector()
    for tratador in (urllib.request.HTTPSHandler(context=ssl.create_default_context()), _Redirecionamento(),
                     urllib.request.HTTPDefaultErrorHandler(), urllib.request.HTTPErrorProcessor()):
        abridor.add_handler(tratador)
    return abridor


def abrir(url: str, metodo: str = "GET", headers: dict | None = None, timeout: float = 60):
    """Abre a URL (já validada) e devolve a resposta HTTP, para uso em ``with``."""
    req = urllib.request.Request(validar_url(url), method=metodo,
                                 headers={"User-Agent": USER_AGENT, **(headers or {})})
    # Exceção ao bandit B310 (urlopen): o esquema e o domínio foram validados acima e o abridor só tem tratador HTTPS
    return _abridor().open(req, timeout=timeout)  # nosec B310


def copiar_limitado(origem, destino, limite: int, bloco: int = 8 * MB) -> int:
    """Copia de um fluxo para outro, recusando passar de ``limite`` bytes. Devolve o total copiado."""
    total = 0
    while dados := origem.read(bloco):
        total += len(dados)
        if total > limite:
            raise ErroRede(f"conteúdo maior que o limite de {limite // MB} MB")
        destino.write(dados)
    return total


def ler(url: str, limite: int = 50 * MB, timeout: float = 120) -> bytes:
    """Conteúdo inteiro de uma URL pequena (APIs, CSVs de referência), com teto de tamanho."""
    with abrir(url, timeout=timeout) as r:
        dados = r.read(limite + 1)
    if len(dados) > limite:
        raise ErroRede(f"resposta maior que o limite de {limite // MB} MB: {url}")
    return dados


def baixar(url: str, destino: Path, limite: int, timeout: float = 600) -> int:
    """Baixa para ``destino`` (via arquivo ``.part``, trocado no fim), com teto de tamanho."""
    parcial = destino.with_name(destino.name + ".part")
    try:
        with abrir(url, timeout=timeout) as r, open(parcial, "wb") as f:
            total = copiar_limitado(r, f, limite)
        os.replace(parcial, destino)
        return total
    finally:
        parcial.unlink(missing_ok=True)


def extrair_membro(arquivo_zip: Path, membro: str, destino: Path, limite: int) -> int:
    """
    Extrai UM membro (nome exato, escolhido pelo chamador) para ``destino``, com teto de tamanho e de taxa de
    compressão. O caminho interno do ZIP nunca é usado para gravar (sem "zip slip").
    """
    with zipfile.ZipFile(arquivo_zip) as z:
        info = z.getinfo(membro)
        if info.file_size > limite:
            raise ErroRede(f"{Path(membro).name}: {info.file_size // MB} MB excede o limite de {limite // MB} MB")
        if info.compress_size and info.file_size / info.compress_size > TAXA_COMPRESSAO_MAX:
            raise ErroRede(f"{Path(membro).name}: taxa de compressão suspeita")
        livre = shutil.disk_usage(destino.parent).free
        if livre < info.file_size * 1.2:
            raise ErroRede(f"espaço em disco insuficiente para extrair {Path(membro).name}")
        with z.open(info) as src, open(destino, "wb") as dst:
            return copiar_limitado(src, dst, limite, 16 * MB)


__all__ = ["DOMINIOS_PERMITIDOS", "ErroRede", "abrir", "baixar", "copiar_limitado", "extrair_membro", "ler",
           "validar_url"]
