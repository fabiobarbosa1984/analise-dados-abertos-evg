"""
Tratamentos dos dados: padronização de conteudistas e regra da Enap (bi/atualizar.py), e filtragem das
campanhas pelo alvo (bi/nucleo.py), para que a campanha de um curso não apareça em todos os gráficos.
"""
import duckdb
import pandas as pd
import pytest

import atualizar
import nucleo as nc

ENAP = atualizar.CONTEUDISTA_ENAP


# ----------------------------------------------------------------------------------- padronização
def test_ler_padronizacao(tmp_path):
    arq = tmp_path / "pad.csv"
    arq.write_text("de;para\n# comentário\nA antigo;A\nA;A novo\nB;B\n;vazio\nsó uma coluna\n\nC;D\n", encoding="utf-8")
    assert atualizar.ler_padronizacao(arq) == [("A", "A novo"), ("A antigo", "A novo"), ("C", "D")]
    assert atualizar.ler_padronizacao(tmp_path / "nao_existe.csv") == []


def test_arquivo_do_projeto_tem_as_padronizacoes_pedidas():
    mapa = dict(atualizar.ler_padronizacao())
    assert mapa["Fundação Escola Nacional de Administração Pública"] == ENAP
    assert mapa["Receita Federal do Brasil"] == "Secretaria Especial da Receita Federal do Brasil"
    assert len(mapa) == 6
    assert not set(mapa) & set(mapa.values())          # nenhum destino é, ele mesmo, uma grafia a trocar


@pytest.fixture()
def tabela():
    con = duckdb.connect()
    con.execute("CREATE TABLE t (cod_curso VARCHAR, conteudista VARCHAR, x INT)")
    linhas = [("c1", ENAP, 1), ("c1", "Unicorreios", 2), ("c1", "Unicorreios", 3),
              ("c2", "Fundação Escola Nacional de Administração Pública", 4), ("c2", "CGU", 5),
              ("c3", ENAP, 6), ("c3", "A", 7), ("c3", "A", 8), ("c3", "B", 9),
              ("c4", "Previdência Social", 10), ("c4", "Ministério da Previdência Social", 11),
              ("c5", ENAP, 12), ("c5", None, 13), ("c6", "X", 14), ("c6", "Y", 15)]
    con.executemany("INSERT INTO t VALUES (?, ?, ?)", linhas)
    pad = [("Fundação Escola Nacional de Administração Pública", ENAP), ("Previdência Social", "Ministério da Previdência Social")]
    atualizar.tratar_conteudistas(con, "t", pad)
    yield {x: (c, o) for x, c, o in con.execute("SELECT x, conteudista, conteudista_original FROM t").fetchall()}
    con.close()


def test_enap_com_um_parceiro_vira_o_parceiro(tabela):
    assert tabela[1] == ("Unicorreios", ENAP)               # o original fica guardado
    assert tabela[2] == ("Unicorreios", "Unicorreios")


def test_padroniza_antes_da_regra_da_enap(tabela):
    # "Fundação Escola..." vira Enap e, como o curso tem a CGU, passa para a CGU
    assert tabela[4][0] == "CGU" and tabela[5][0] == "CGU"
    assert tabela[10] == ("Ministério da Previdência Social", "Previdência Social")


def test_enap_com_varios_parceiros_vai_para_o_principal(tabela):
    assert tabela[6][0] == "A" and tabela[9][0] == "B"


def test_enap_sozinha_ou_com_vazio_continua(tabela):
    assert tabela[12][0] == ENAP and tabela[13][0] is None
    assert tabela[14][0] == "X" and tabela[15][0] == "Y"     # sem Enap: nada muda


def test_base_carregada_tem_conteudista_original(con):
    n, iguais = con.execute("""SELECT count(*), count(*) FILTER (WHERE conteudista IS NOT DISTINCT FROM conteudista_original)
                               FROM matriculas""").fetchone()
    assert n == iguais          # a base sintética não tem grafias a padronizar nem Enap com parceiro


# ----------------------------------------------------------------------------------- campanhas
def _camps():
    return pd.DataFrame({
        "nome": ["Geral", "Curso A", "Trilha", "Temática", "UF", "Tipo estranho"],
        "tipo_filtro": ["todos", "curso", "curso", "tematica", "uf", "xyz"],
        "valor_filtro": ["", "Curso A", "Curso B | curso  c ", "Gestão", "BA", "?"],
        "inicio": pd.Timestamp("2026-01-01"), "fim": pd.Timestamp("2026-01-10")})


def test_valores_e_alvo():
    assert nc.valores_campanha("Curso B | curso  c ") == ["Curso B", "curso  c"]
    assert nc.valores_campanha("") == [] and nc.valores_campanha(None) == []
    assert nc.descrever_alvo(_camps().iloc[2]) == "Curso: Curso B, curso  c"
    assert nc.descrever_alvo(_camps().iloc[0]) == "Plataforma inteira"
    assert nc.tipo_campanha("xyz") == "todos" and nc.tipo_campanha(" Curso ") == "curso"


@pytest.mark.parametrize("contexto, esperado", [
    ({}, {"Geral", "Tipo estranho"}),                                            # gráfico geral: só as gerais
    ({"curso": {"Curso A"}}, {"Geral", "Tipo estranho", "Curso A"}),
    ({"curso": {"Curso C"}}, {"Geral", "Tipo estranho", "Trilha"}),              # um dos alvos, sem caixa/espaços
    ({"tematica": {"gestão"}, "uf": {"BA"}}, {"Geral", "Tipo estranho", "Temática", "UF"}),
])
def test_campanhas_relevantes(contexto, esperado):
    assert set(nc.campanhas_relevantes(_camps(), contexto).nome) == esperado


def test_contexto_de_um_curso(base):
    dc = nc.cursos(nc.versao_db())
    r = dc.iloc[0]
    ctx = nc.contexto_campanhas(cod_curso=r.cod_curso)
    assert ctx["curso"] == {r.nome_curso} and ctx["conteudista"] == {r.conteudista}
    f = nc.Filtros(inicio=pd.Timestamp("2026-01-01").date(), fim=pd.Timestamp("2026-02-01").date(), conteudistas=["CGU"],
                   ufs=["BA"])
    ctx = nc.contexto_campanhas(f)
    assert ctx["curso"] == set(dc[dc.conteudista == "CGU"].nome_curso) and ctx["uf"] == {"BA"}
    assert nc.contexto_campanhas(nc.Filtros(inicio=f.inicio, fim=f.fim))["curso"] == set()
