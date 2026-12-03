"""
Agendador da atualização diária e disparo da carga pelo painel.

No contêiner, roda como linha de execução do próprio painel (``bi/servidor.py``, com ``BI_EVG_AGENDAR=1``); também
roda sozinho (``python bi/agendador.py``). A cada 5 minutos verifica se a carga do dia é devida (:func:`deve_rodar`):
a partir do horário configurado (``BI_EVG_HORA``, padrão 07:00, fuso ``TZ``) e enquanto não houver uma verificação
bem-sucedida da fonte **no dia**. Assim, se o computador estava desligado ou suspenso no horário, a carga roda
quando ele voltar; se a carga falhar, é tentada de novo a cada 3 horas até o fim do dia. Sem base, a primeira carga
começa na hora.

A carga roda num **processo separado** (``python bi/atualizar.py``, argumentos fixos, sem shell): a memória dela
volta ao sistema ao fim, e uma falha não derruba o painel. A trava ``data/carga.lock`` (:mod:`trava_carga`)
garante uma carga por vez, qualquer que seja a origem.

A página Sobre os dados pode disparar a carga (:func:`disparar_pelo_painel`), só se os dados ainda não foram
atualizados no dia, nenhuma carga está rodando e a última tentativa tem mais de 30 minutos. Para desligar o botão,
``BI_EVG_CARGA_PELO_PAINEL=0``.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import re
import subprocess  # nosec B404  # só para iniciar a carga: executável e argumentos fixos, sem shell
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import ARQ_TRAVA, DB, ESTADO  # noqa: E402
from trava_carga import em_andamento, ultima_tentativa  # noqa: E402

log = logging.getLogger("agendador")
ATUALIZAR = Path(__file__).resolve().parent / "atualizar.py"
#: Intervalo entre tentativas automáticas depois de uma falha no mesmo dia.
REPETIR_APOS = dt.timedelta(hours=3)
#: Intervalo mínimo entre o início de uma carga (qualquer origem) e um novo disparo pelo painel.
INTERVALO_PAINEL = dt.timedelta(minutes=30)
ORIGENS = ("agendador", "painel", "manual")


def ler_hora(texto: str | None) -> dt.time:
    """``"07:00"`` → ``time(7, 0)``; recusa formatos fora de HH:MM."""
    m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", (texto or "07:00").strip())
    if not m:
        raise ValueError(f"BI_EVG_HORA inválida: {texto!r} (use HH:MM, ex.: 07:00)")
    return dt.time(int(m.group(1)), int(m.group(2)))


def proxima_execucao(agora: dt.datetime, hora: dt.time) -> dt.datetime:
    """Próximo instante ``hora`` estritamente depois de ``agora`` (mesmo fuso de ``agora``)."""
    alvo = agora.replace(hour=hora.hour, minute=hora.minute, second=0, microsecond=0)
    return alvo if alvo > agora else alvo + dt.timedelta(days=1)


def ultima_verificacao(arquivo: Path = ESTADO) -> dt.datetime | None:
    """
    Momento da última carga bem-sucedida (com arquivo novo ou só confirmando que não há), de ``estado.json``.
    Estados antigos, sem ``verificado_em``, usam ``atualizado_em``.
    """
    try:
        estado = json.loads(Path(arquivo).read_text(encoding="utf-8"))
        texto = estado.get("verificado_em") or estado.get("atualizado_em")
        return dt.datetime.fromisoformat(texto) if texto else None
    except (OSError, ValueError, TypeError):
        return None


def deve_rodar(agora: dt.datetime, hora: dt.time, verificado_em: dt.datetime | None,
               tentativa_em: dt.datetime | None, repetir_apos: dt.timedelta = REPETIR_APOS) -> bool:
    """
    A carga automática do dia é devida: já passou do ``hora`` de hoje, não houve verificação bem-sucedida hoje e a
    última tentativa (se houver) foi há pelo menos ``repetir_apos``.
    """
    if agora.time() < hora:
        return False
    if verificado_em is not None and verificado_em.date() >= agora.date():
        return False
    return tentativa_em is None or agora - tentativa_em >= repetir_apos


def situacao_painel(agora: dt.datetime, verificado_em: dt.datetime | None, rodando: bool,
                    tentativa_em: dt.datetime | None, intervalo: dt.timedelta = INTERVALO_PAINEL) -> tuple[bool, str]:
    """Se o botão da página Sobre os dados pode disparar a carga agora, e a frase que explica o porquê."""
    if rodando:
        return False, "Há uma atualização em andamento. Ela leva de 15 a 25 minutos; o painel passa a mostrar os dados novos sozinho."
    if verificado_em is not None and verificado_em.date() >= agora.date():
        return False, f"Os dados já foram atualizados hoje, às {verificado_em:%H:%M}."
    if tentativa_em is not None and agora - tentativa_em < intervalo:
        libera = tentativa_em + intervalo
        return False, (f"Uma atualização foi tentada às {tentativa_em:%H:%M} sem sucesso. "
                       f"Nova tentativa liberada a partir das {libera:%H:%M}.")
    quando = f"em {verificado_em:%d/%m/%Y às %H:%M}" if verificado_em else "ainda não registrada"
    return True, f"Os dados ainda não foram atualizados hoje (última atualização {quando})."


def rodar_carga(origem: str = "agendador") -> int:
    """Executa uma carga completa num processo separado e devolve o código de saída (0 = sucesso, 2 = já havia outra)."""
    if origem not in ORIGENS:
        raise ValueError(f"origem inválida: {origem!r}")
    comando = [sys.executable, str(ATUALIZAR), "--origem", origem]
    return subprocess.run(comando, check=False).returncode  # nosec B603  # executável e argumentos fixos, sem shell


def laco(hora: dt.time, pausa: float = 300) -> None:
    """Primeira carga (se não houver base) e depois a carga do dia sempre que :func:`deve_rodar`, para sempre."""
    log.info("Agendador ativo: carga diária a partir das %s (verifica a cada %d min).", f"{hora:%H:%M}", pausa // 60)
    while True:
        agora = dt.datetime.now()
        if not DB.exists():
            log.info("Base ausente: primeira carga agora.")
            log.info("Primeira carga terminou com código %s.", rodar_carga())
        elif deve_rodar(agora, hora, ultima_verificacao(), ultima_tentativa(ARQ_TRAVA)) and not em_andamento(ARQ_TRAVA):
            codigo = rodar_carga()
            log.info("Atualização terminou com código %s.%s", codigo,
                     "" if codigo == 0 else f" Nova tentativa em {REPETIR_APOS.seconds // 3600} h, se ainda for preciso.")
        time.sleep(pausa)


def _laco_protegido(hora: dt.time) -> None:
    while True:                                # uma falha inesperada não derruba o painel nem para o agendamento
        try:
            laco(hora)
        except Exception:  # noqa: BLE001
            log.exception("Agendador falhou; recomeça em 5 minutos.")
            time.sleep(300)


def _configurar_log() -> None:
    if not log.handlers:                               # mensagens no log do contêiner (docker logs)
        saida = logging.StreamHandler()
        saida.setFormatter(logging.Formatter("%(asctime)s %(levelname)s agendador: %(message)s"))
        log.addHandler(saida)
        log.setLevel(logging.INFO)
        log.propagate = False


def iniciar_em_segundo_plano() -> threading.Thread:
    """Inicia o agendador numa linha de execução do processo do painel (a carga em si roda em processo separado)."""
    hora = ler_hora(os.environ.get("BI_EVG_HORA"))     # valida já na partida: horário errado impede de subir
    _configurar_log()
    t = threading.Thread(target=_laco_protegido, args=(hora,), name="agendador", daemon=True)
    t.start()
    return t


# ----------------------------------------------------------------------------- disparo pelo painel
_disparo: threading.Thread | None = None
_disparo_trava = threading.Lock()


def painel_pode_disparar() -> bool:
    """O botão existe (``BI_EVG_CARGA_PELO_PAINEL`` diferente de ``0``)."""
    return os.environ.get("BI_EVG_CARGA_PELO_PAINEL", "1").strip() != "0"


def situacao_atual() -> tuple[bool, str]:
    """:func:`situacao_painel` com o estado real (arquivo de estado, trava e disparo deste processo)."""
    rodando = em_andamento(ARQ_TRAVA) or (_disparo is not None and _disparo.is_alive())
    return situacao_painel(dt.datetime.now(), ultima_verificacao(), rodando, ultima_tentativa(ARQ_TRAVA))


def disparar_pelo_painel(quem: str | None = None) -> tuple[bool, str]:
    """
    Inicia a carga em segundo plano se :func:`situacao_atual` permitir. Devolve ``(iniciou, mensagem)``. Registra
    o pedido no log (com o IP de quem pediu, se conhecido).
    """
    global _disparo
    if not painel_pode_disparar():
        return False, "A atualização pelo painel está desligada nesta instalação."
    with _disparo_trava:
        pode, motivo = situacao_atual()
        if not pode:
            return False, motivo
        _configurar_log()
        log.info("Atualização pedida pelo painel%s.", f" (IP {quem})" if quem else "")

        def _rodar() -> None:
            codigo = rodar_carga("painel")
            log.info("Atualização pedida pelo painel terminou com código %s.", codigo)

        _disparo = threading.Thread(target=_rodar, name="carga-painel", daemon=True)
        _disparo.start()
    return True, "Atualização iniciada. Leva de 15 a 25 minutos; o painel passa a mostrar os dados novos sozinho."


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s agendador: %(message)s")
    laco(ler_hora(os.environ.get("BI_EVG_HORA")))


if __name__ == "__main__":
    main()
