"""
Agendador da atualização diária no contêiner. Roda como linha de execução do próprio painel (``bi/servidor.py``,
com ``BI_EVG_AGENDAR=1``) ou sozinho (``python bi/agendador.py``).

Espera até o horário configurado (``BI_EVG_HORA``, padrão 07:00, no fuso ``TZ``/America/Sao_Paulo), roda a
carga (:func:`atualizar.main`) num **processo filho** (a memória da carga volta ao sistema ao fim) e repete.
Na partida, se ainda não há base, faz a primeira carga imediatamente.

Fora do contêiner (desenvolvimento), rode a carga à mão: ``scripts/windows/atualizar.bat`` ou ``scripts/linux/atualizar.sh``.
"""
from __future__ import annotations

import datetime as dt
import logging
import multiprocessing
import os
import re
import sys
import threading
import time
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import DB  # noqa: E402

log = logging.getLogger("agendador")
FUSO = ZoneInfo(os.environ.get("TZ") or "America/Sao_Paulo")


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


def _carga() -> None:                      # roda no processo filho
    import atualizar
    sys.argv = ["atualizar.py"]
    sys.exit(atualizar.main())


def rodar_carga() -> int:
    """Executa uma carga completa num processo separado e devolve o código de saída (0 = sucesso)."""
    proc = multiprocessing.get_context("spawn").Process(target=_carga, name="carga")
    proc.start()
    proc.join()
    return proc.exitcode or 0


def laco(hora: dt.time) -> None:
    """Primeira carga (se não houver base) e depois uma carga por dia, para sempre."""
    if not DB.exists():
        log.info("Base ausente: primeira carga agora.")
        log.info("Primeira carga terminou com código %s.", rodar_carga())
    while True:
        alvo = proxima_execucao(dt.datetime.now(FUSO), hora)
        log.info("Próxima atualização: %s", f"{alvo:%d/%m/%Y %H:%M %Z}")
        while (falta := (alvo - dt.datetime.now(FUSO)).total_seconds()) > 0:
            time.sleep(min(falta, 300))       # acorda a cada 5 min (relógio ajustado, contêiner pausado)
        codigo = rodar_carga()
        log.info("Atualização terminou com código %s.", codigo)


def _laco_protegido(hora: dt.time) -> None:
    while True:                                # uma falha inesperada não derruba o painel nem para o agendamento
        try:
            laco(hora)
        except Exception:  # noqa: BLE001
            log.exception("Agendador falhou; recomeça em 5 minutos.")
            time.sleep(300)


def iniciar_em_segundo_plano() -> threading.Thread:
    """Inicia o agendador numa linha de execução do processo do painel (a carga em si roda em processo filho)."""
    hora = ler_hora(os.environ.get("BI_EVG_HORA"))     # valida já na partida: horário errado impede de subir
    if not log.handlers:                               # mensagens no log do contêiner (docker logs)
        saida = logging.StreamHandler()
        saida.setFormatter(logging.Formatter("%(asctime)s %(levelname)s agendador: %(message)s"))
        log.addHandler(saida)
        log.setLevel(logging.INFO)
        log.propagate = False
    t = threading.Thread(target=_laco_protegido, args=(hora,), name="agendador", daemon=True)
    t.start()
    return t


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s agendador: %(message)s")
    laco(ler_hora(os.environ.get("BI_EVG_HORA")))


if __name__ == "__main__":
    main()
