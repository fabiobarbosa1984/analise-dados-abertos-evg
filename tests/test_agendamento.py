"""Carga diária: quando o agendador roda, quando o botão do painel libera e a trava de uma carga por vez."""
import datetime as dt
import json
import os
import subprocess  # nosec B404
import sys
from pathlib import Path

import pytest

import agendador as ag
import trava_carga as tc

RAIZ = Path(__file__).resolve().parents[1]
H7 = dt.time(7, 0)
HOJE = dt.datetime(2026, 12, 3)


def t(h, m=0, dia=HOJE):
    return dia.replace(hour=h, minute=m)


def test_deve_rodar_so_depois_do_horario_e_se_nao_houve_verificacao_hoje():
    ontem = t(7, 30, HOJE - dt.timedelta(days=1))
    assert not ag.deve_rodar(t(6, 59), H7, ontem, None)                       # antes do horário
    assert ag.deve_rodar(t(7, 0), H7, ontem, None)                            # no horário
    assert ag.deve_rodar(t(15, 0), H7, ontem, ontem)                          # computador ligado só à tarde
    assert not ag.deve_rodar(t(15, 0), H7, t(7, 20), t(7, 0))                 # já verificado hoje
    assert ag.deve_rodar(t(7, 0), H7, None, None)                             # nunca verificado


def test_deve_rodar_repete_falha_a_cada_tres_horas():
    ontem = HOJE - dt.timedelta(days=1)
    assert not ag.deve_rodar(t(9, 59), H7, ontem, t(7, 0))
    assert ag.deve_rodar(t(10, 0), H7, ontem, t(7, 0))


def test_situacao_painel_libera_so_sem_atualizacao_hoje():
    ontem = t(7, 30, HOJE - dt.timedelta(days=1))
    pode, msg = ag.situacao_painel(t(9), ontem, False, ontem)
    assert pode and "ainda não foram atualizados hoje" in msg
    pode, msg = ag.situacao_painel(t(9), t(7, 25), False, t(7))
    assert not pode and "já foram atualizados hoje, às 07:25" in msg
    pode, msg = ag.situacao_painel(t(9), ontem, True, t(8, 50))
    assert not pode and "em andamento" in msg
    pode, msg = ag.situacao_painel(t(9), ontem, False, t(8, 45))               # falhou há 15 min
    assert not pode and "09:15" in msg
    assert ag.situacao_painel(t(9, 15), ontem, False, t(8, 45))[0]


def test_ultima_verificacao_le_estado_novo_e_antigo(tmp_path):
    arq = tmp_path / "estado.json"
    assert ag.ultima_verificacao(arq) is None
    arq.write_text(json.dumps({"atualizado_em": "2026-12-01T10:10:40"}), encoding="utf-8")
    assert ag.ultima_verificacao(arq) == dt.datetime(2026, 12, 1, 10, 10, 40)
    arq.write_text(json.dumps({"atualizado_em": "2026-12-01T10:10:40", "verificado_em": "2026-12-02T07:05:00"}),
                   encoding="utf-8")
    assert ag.ultima_verificacao(arq) == dt.datetime(2026, 12, 2, 7, 5)
    arq.write_text("{quebrado", encoding="utf-8")
    assert ag.ultima_verificacao(arq) is None


def test_trava_uma_carga_por_vez(tmp_path):
    arq = tmp_path / "carga.lock"
    assert not tc.em_andamento(arq) and tc.ultima_tentativa(arq) is None
    with tc.Trava(arq, "agendador"):
        assert tc.em_andamento(arq)
        with pytest.raises(tc.CargaEmAndamento), tc.Trava(arq, "painel"):
            pass
    assert not tc.em_andamento(arq)
    assert "agendador" in arq.read_text()
    assert tc.ultima_tentativa(arq) is not None
    with tc.Trava(arq, "painel"):                                              # liberada de novo
        pass


def test_carga_real_respeita_a_trava(tmp_path):
    """Um ``python bi/atualizar.py`` de verdade não roda enquanto outra carga tem a trava (sai com código 2)."""
    with tc.Trava(tmp_path / "carga.lock", "agendador"):
        env = {**os.environ, "BI_EVG_DADOS": str(tmp_path), "BI_EVG_OFFLINE": "1"}
        r = subprocess.run([sys.executable, str(RAIZ / "bi" / "atualizar.py"), "--referencias", "--origem", "painel"],  # nosec B603
                           env=env, capture_output=True, text=True, timeout=120, check=False)
    assert r.returncode == 2, r.stderr


def test_rodar_carga_so_aceita_origens_conhecidas():
    with pytest.raises(ValueError):
        ag.rodar_carga("; rm -rf /")


def test_botao_pode_ser_desligado(monkeypatch):
    monkeypatch.setenv("BI_EVG_CARGA_PELO_PAINEL", "0")
    assert not ag.painel_pode_disparar()
    assert ag.disparar_pelo_painel()[0] is False
    monkeypatch.delenv("BI_EVG_CARGA_PELO_PAINEL")
    assert ag.painel_pode_disparar()
