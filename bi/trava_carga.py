"""
Trava da carga: garante **uma carga por vez**, venha ela do agendador, do botão da página Sobre os dados ou de um
comando manual (``python bi/atualizar.py``).

Usa trava do sistema operacional sobre ``data/carga.lock`` (``fcntl.flock`` no Linux/macOS, ``msvcrt.locking`` no
Windows): se o processo da carga morrer, o sistema libera a trava sozinho, sem arquivo "órfão" para apagar. O
arquivo guarda o início e a origem da última tentativa, e a data de modificação dele serve de "última tentativa"
para o intervalo mínimo entre disparos pelo painel.
"""
from __future__ import annotations

import datetime as dt
import os
import sys
from pathlib import Path

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl


def _travar(fd: int) -> bool:
    try:
        if sys.platform == "win32":
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _soltar(fd: int) -> None:
    if sys.platform == "win32":
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(fd, fcntl.LOCK_UN)


class CargaEmAndamento(RuntimeError):
    """Outra carga está rodando."""


class Trava:
    """
    ``with Trava(arquivo, "agendador"):`` executa o bloco com a trava; se outra carga já a tem, levanta
    :class:`CargaEmAndamento` sem esperar.
    """

    def __init__(self, arquivo: Path, origem: str = "manual"):
        self.arquivo, self.origem, self._fd = Path(arquivo), origem, None

    def __enter__(self) -> Trava:
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.arquivo, os.O_RDWR | os.O_CREAT, 0o600)
        if not _travar(fd):
            os.close(fd)
            raise CargaEmAndamento(f"outra carga está em andamento ({self.arquivo})")
        # registra a tentativa a partir do 2º byte (o 1º é a região travada no Windows)
        info = f" {dt.datetime.now().isoformat(timespec='seconds')} {self.origem} pid={os.getpid()}\n"
        os.lseek(fd, 1, os.SEEK_SET)
        os.write(fd, info.encode())
        os.ftruncate(fd, 1 + len(info))
        self._fd = fd
        return self

    def __exit__(self, *exc) -> None:
        if self._fd is not None:
            _soltar(self._fd)
            os.close(self._fd)
            self._fd = None


def em_andamento(arquivo: Path) -> bool:
    """Indica se alguma carga está com a trava agora (testa e solta na hora)."""
    if not Path(arquivo).exists():
        return False
    fd = os.open(arquivo, os.O_RDWR)
    try:
        if _travar(fd):
            _soltar(fd)
            return False
        return True
    finally:
        os.close(fd)


def ultima_tentativa(arquivo: Path) -> dt.datetime | None:
    """Início da última carga (qualquer origem), pela data de modificação do arquivo da trava."""
    p = Path(arquivo)
    return dt.datetime.fromtimestamp(p.stat().st_mtime) if p.exists() else None
