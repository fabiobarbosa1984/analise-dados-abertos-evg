"""
Pontos de atenção: funções puras (colisões, variantes de nome, relatório) e todas as verificações rodando na
base sintética, com resultado bem formado.
"""
import datetime as dt

import pandas as pd
import pytest

import atencao as at
import nucleo as nc


# ----------------------------------------------------------------------------------------- funções puras
def test_colisoes_esperadas():
    assert at.colisoes_esperadas(24_468_003, 10) == pytest.approx(272.2, abs=0.5)
    assert at.colisoes_esperadas(7_027_595, 10) == pytest.approx(22.5, abs=0.5)
    assert at.colisoes_esperadas(1000, 16) < 1e-12


def test_variantes_de_nome_encontra_grafias():
    nomes = ["FUNDACENTRO - Fundação Jorge Duprat Figueiredo de Segurança e Medicina do Trabalho",
             "FUNDACENTRO - Fundação Jorge Duprat de Segurança e Medicina do Trabalho",
             "Ministério da Previdência Social", "Previdência Social",
             "Ministério da Fazenda", "Ministério da Saúde", "Anvisa", "", None]
    pares = {(a, b) for a, b, _ in at.variantes_de_nome(nomes)}
    assert (nomes[0], nomes[1]) in pares or (nomes[1], nomes[0]) in pares
    assert ("Ministério da Previdência Social", "Previdência Social") in pares
    assert ("Ministério da Fazenda", "Ministério da Saúde") not in pares     # só "ministério" em comum


def test_variantes_de_nome_ignora_acentos_e_preposicoes():
    pares = at.variantes_de_nome(["Agência Nacional de Águas", "Agencia Nacional das Aguas"])
    assert pares and pares[0][2] == 1.0


def test_variantes_ordena_do_mais_parecido():
    pares = at.variantes_de_nome(["A B C D", "A B C D E", "A B C", "X Y"])
    assert [p[2] for p in pares] == sorted([p[2] for p in pares], reverse=True)


def test_relatorio_markdown_so_traz_achados():
    pontos = [at.Ponto("x", at.OPORTUNIDADE, "baixa", "Info", "texto **forte**", "imp", "rec"),
              at.Ponto("y", at.QUALIDADE_DADOS, "alta", "Grave", "problema", "imp", "rec"),
              at._ok("z", at.QUALIDADE_DADOS, "Tudo certo", "ok")]
    md = at.relatorio_markdown(pontos, "Últimos 12 meses")
    assert "Grave" in md and "Info" in md and "Tudo certo" not in md
    assert "**" not in md.split("Últimos 12 meses", 1)[1].replace("# ", "")
    assert md.index("## Qualidade dos dados") < md.index("## Oportunidade de melhoria")


def test_executar_isola_falhas():
    def quebra(*_):
        raise RuntimeError("falhou")

    def bem(*_):
        return at._ok("b", at.OPORTUNIDADE, "B", "ok")
    pontos, erros = at.executar([quebra, bem, lambda *_: None])
    assert [p.id for p in pontos] == ["b"] and erros[0][0] == "quebra"


# ----------------------------------------------------------------------------------------- base sintética
@pytest.fixture(scope="module")
def ref(base):
    return nc.info()["ultimo_dia"]


@pytest.mark.parametrize("fn", at.QUALIDADE, ids=lambda fn: fn.__name__)
def test_verificacoes_de_qualidade(ref, fn):
    _confere(fn(ref))


@pytest.mark.parametrize("fn", at.OPORTUNIDADES, ids=lambda fn: fn.__name__)
@pytest.mark.parametrize("recorte", ["12 meses", "todo histórico", "nordeste"])
def test_oportunidades(ref, fn, recorte):
    f = {"12 meses": nc.Filtros(inicio=ref - dt.timedelta(days=364), fim=ref),
         "todo histórico": nc.Filtros(inicio=dt.date(2000, 1, 1), fim=ref),
         "nordeste": nc.Filtros(inicio=ref - dt.timedelta(days=364), fim=ref, regioes=["Nordeste"])}[recorte]
    _confere(fn(f, ref))


def _confere(p):
    if p is None:          # verificação que não se aplica ao recorte
        return
    assert isinstance(p, at.Ponto)
    assert p.categoria in (at.QUALIDADE_DADOS, at.OPORTUNIDADE)
    assert p.prioridade in at.PRIORIDADES
    assert p.titulo and p.resumo
    if not p.ok:
        assert p.impacto and p.recomendacao, p.id
    if p.exemplos is not None:
        assert isinstance(p.exemplos, pd.DataFrame)


def test_codigos_sem_colisao_na_base_sintetica(ref):
    """A base sintética não tem códigos de matrícula repetidos: o texto não pode falar em colisão de matrícula."""
    p = at.q_codigos(ref)
    assert p.ok or p.resumo.startswith("Nenhum código de matrícula repetido"), p.resumo


def test_completude_conta_raca_nao_informada(ref, verdade):
    p = at.q_completude(ref)
    df = pd.DataFrame(verdade["registros"])
    df["dia"] = pd.to_datetime(df.dt_matricula).dt.date
    j = df[(df.dia >= ref - dt.timedelta(days=364)) & (df.dia <= ref)]
    esperado = (j.raca.isna() | (j.raca == "") | (j.raca == "Não quero informar")).mean()
    if p.exemplos is not None:
        obtido = p.exemplos.set_index("campo").pct.iloc[0]
        assert obtido == pytest.approx(esperado, abs=1e-9)
