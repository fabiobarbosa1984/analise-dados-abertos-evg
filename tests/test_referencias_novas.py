"""
Referências da Esplanada e do acesso digital: funções puras de ``siape.py`` (normalização, correspondência de
órgãos, natureza do órgão) e ``inep.py`` (índice e faixas), agregação de arquivos pequenos no layout oficial,
tabelas montadas pelo pipeline e páginas na base sintética.
"""
import pandas as pd
import pytest

import inep
import siape


# ----------------------------------------------------------------------------------------- SIAPE
def test_normalizar_tira_acentos_uf_e_ifs():
    assert siape.normalizar("Universidade Federal Fluminense - RJ") == ["universidade", "federal", "fluminense"]
    assert siape.normalizar("Instituto Federal de Educação, Ciência e Tecnologia de São Paulo") == \
        ["instituto", "federal", "sao", "paulo"]
    assert siape.normalizar("Fundação Nacional do Índio") == ["nacional", "indio"]


def test_semelhanca_aceita_abreviacoes():
    a = siape.normalizar("Ministério da Gestão e da Inovação em Serviços Públicos")
    b = siape.normalizar("MIN GESTAO E INOV EM SERV PUBLICOS")
    assert siape.semelhanca(a, b) == 1.0
    assert siape.semelhanca(siape.normalizar("Ministério da Saúde"), siape.normalizar("Ministério da Fazenda")) == 0.5


def _orgaos():
    return pd.DataFrame({"cod_org": ["1", "2", "3", "4", "5"],
                         "orgao": ["MINISTERIO DA FAZENDA", "Instituto Federal de São Paulo",
                                   "MIN GESTAO E INOV EM SERV PUBLICOS", "Universidade Federal do Rio Grande do Norte",
                                   "Universidade Federal do Rio Grande do Sul"]})


def test_casar_orgaos_ordem_dos_metodos():
    inst = ["Ministério da Fazenda", "Instituto Federal de Educação, Ciência e Tecnologia de São Paulo",
            "Ministério da Gestão e da Inovação em Serviços Públicos", "Receita Federal do Brasil",
            "Polícia Federal", "Universidade Federal do Rio Grande", None, ""]
    aliases = {"Receita Federal do Brasil": "MINISTERIO DA FAZENDA", "Polícia Federal": "-"}
    c = siape.casar_orgaos(inst, _orgaos(), aliases).set_index("instituicao")
    assert c.loc["Ministério da Fazenda"].tolist() == ["1", "nome"]
    assert c.loc["Instituto Federal de Educação, Ciência e Tecnologia de São Paulo"].tolist() == ["2", "nome"]
    assert c.loc["Ministério da Gestão e da Inovação em Serviços Públicos"].tolist() == ["3", "semelhanca"]
    assert c.loc["Receita Federal do Brasil"].tolist() == ["1", "manual"]
    assert pd.isna(c.loc["Polícia Federal", "cod_org"]) and c.loc["Polícia Federal", "metodo"] == "manual"
    # "Rio Grande" fica a 0,8 do RN e do RS: empate, sem correspondência (não chuta)
    assert pd.isna(c.loc["Universidade Federal do Rio Grande", "cod_org"])
    assert len(c) == 6


def test_ler_aliases(tmp_path):
    arq = tmp_path / "a.csv"
    arq.write_text("instituicao;orgao_siape\n# nota\nA;B\nC;-\n;x\n", encoding="utf-8")
    assert siape.ler_aliases(arq) == {"A": "B", "C": "-"}
    assert siape.ler_aliases(tmp_path / "nao.csv") == {}


@pytest.mark.parametrize("nome, tipo", [
    ("Ministério da Saúde", "Ministérios e órgãos da Presidência"),
    ("MIN DA INTEG E DO DESENV REGIONAL", "Ministérios e órgãos da Presidência"),
    ("Presidência da República", "Ministérios e órgãos da Presidência"),
    ("Agência Nacional de Águas", "Agências reguladoras"),
    ("UNIV. FEDERAL DO DELTA DO PARNAIBA", "Universidades e institutos federais"),
    ("Colégio Pedro II", "Universidades e institutos federais"),
    ("Instituto Nacional do Seguro Social", "Autarquias e fundações"),
])
def test_tipo_orgao(nome, tipo):
    assert siape.tipo_orgao(nome) == tipo


def test_agregar_siape_conta_pessoas_e_exclui_fora(tmp_path):
    cab = ("Id_SERVIDOR_PORTAL;NOME;COD_ORG_EXERCICIO;ORG_EXERCICIO;ORGSUP_EXERCICIO;SITUACAO_VINCULO")
    linhas = [cab, "1;A;10;Órgão X;Ministério Y;ATIVO PERMANENTE", "1;A;10;Órgão X;Ministério Y;ATIVO PERMANENTE",
              "2;B;10;Órgão X;Ministério Y;CONTRATO TEMPORARIO", "3;C;20;Prefeitura Municipal;Sem informação;CEDIDO",
              "4;D;-1;Sem informação;Sem informação;ATIVO PERMANENTE", "5;E;10;Órgão X;Ministério Y;NOMEADO CARGO COMIS."]
    arq = tmp_path / "c.csv"
    arq.write_bytes("\n".join(linhas).encode("latin-1"))
    df = siape.agregar(arq)
    assert df.to_dict("records") == [{"cod_org": "10", "orgao": "Órgão X", "orgao_superior": "Ministério Y",
                                      "servidores": 2}]


# ----------------------------------------------------------------------------------------- INEP
def test_indice_e_faixas():
    df = pd.DataFrame({"pct_internet_alunos": [0, .5, 1, .2, .8, .6], "pct_banda_larga": [0, .5, 1, .2, .8, .6],
                       "pct_computador_alunos": [0, .5, 1, .2, .8, .6], "pct_laboratorio": [0, .5, 1, .2, .8, .6]})
    out = inep.indice_e_faixas(df)
    assert out.indice_digital.tolist() == pytest.approx([0, 50, 100, 20, 80, 60])
    assert out.faixa_digital.iloc[0] == "1. Muito baixo" and out.faixa_digital.iloc[2] == "5. Muito alto"


def test_agregar_inep_pondera_por_alunos_e_filtra_rede(tmp_path):
    cab = ("CO_MUNICIPIO;TP_DEPENDENCIA;TP_SITUACAO_FUNCIONAMENTO;QT_MAT_BAS;IN_INTERNET_ALUNOS;IN_BANDA_LARGA;"
           "QT_DESKTOP_ALUNO;QT_COMP_PORTATIL_ALUNO;QT_TABLET_ALUNO;IN_LABORATORIO_INFORMATICA")
    linhas = [cab,
              "100;3;1;300;1;1;10;0;0;1",     # municipal, com tudo, 300 alunos
              "100;2;1;100;0;0;0;0;;0",       # estadual, sem nada, 100 alunos
              "100;4;1;999;1;1;1;1;1;1",      # privada: fora
              "100;3;2;999;1;1;1;1;1;1",      # paralisada: fora
              "200;1;1;50;1;1;1;1;1;1"]       # federal: fora -> município 200 some
    arq = tmp_path / "e.csv"
    arq.write_bytes("\n".join(linhas).encode("latin-1"))
    df = inep.agregar(arq, 2024)
    assert df.cod_ibge.tolist() == [100] and df.escolas.iloc[0] == 2 and df.alunos.iloc[0] == 400
    assert df.pct_internet_alunos.iloc[0] == pytest.approx(0.75)
    assert df.indice_digital.iloc[0] == pytest.approx(75)


# ----------------------------------------------------------------------------------------- pipeline e páginas
def test_pipeline_monta_tabelas(con):
    assert con.execute("SELECT count(*) FROM acesso_digital_municipio").fetchone()[0] == 10
    assert con.execute("SELECT count(*) FROM matriculas WHERE faixa_digital IS NOT NULL").fetchone()[0] > 0
    corr = dict(con.execute("SELECT instituicao, cod_org FROM orgao_correspondencia").fetchall())
    assert corr["Ministério da Saúde"] == "36000"
    assert corr["Ministério da Gestão e da Inovação em Serviços Públicos"] == "46000"
    assert corr["Polícia Federal"] is None
    tipos = dict(con.execute("SELECT orgao, tipo_orgao FROM siape_orgao").fetchall())
    assert tipos["Universidade Federal de Teste"] == "Universidades e institutos federais"


def _abrir(pagina, estado=None):
    from test_paginas import _abrir as abrir
    return abrir(pagina, estado)


def test_esplanada_interacoes(base):
    at = _abrir("esplanada", {"f_periodo": "Todo o histórico"})
    assert not at.exception, [e.value for e in at.exception]
    rotulos = [m.label for m in at.metric]
    assert "Adesão no Executivo Federal" in rotulos and "Órgãos com alunos" in rotulos
    for ordem in ("Servidores com matrícula", "YoY"):
        at.selectbox(key="es_ordem").set_value(ordem).run()
    at.button_group(key="es_perfil_dim").set_value("Região").run()
    at.selectbox(key="es_orgao").select_index(len(at.selectbox(key="es_orgao").options) - 1).run()
    assert not at.exception, [e.value for e in at.exception]


def test_filtro_de_acesso_digital_muda_os_numeros(base):
    todos = _abrir(None, {"f_periodo": "Todo o histórico"})
    baixo = _abrir(None, {"f_periodo": "Todo o histórico", "f_digitais": ["1. Muito baixo"]})

    def matriculas(at):
        return next(m.value for m in at.metric if m.label == "Matrículas")
    assert not baixo.exception and matriculas(todos) != matriculas(baixo)


def test_geografia_mapa_digital(base):
    at = _abrir("geografia", {"f_periodo": "Todo o histórico"})
    at.button_group(key="geo_mapa_mun_camada").set_value("Acesso digital").run()
    assert not at.exception, [e.value for e in at.exception]


def test_consolidar_junta_codigos_do_mesmo_orgao():
    org = pd.DataFrame({"cod_org": ["1", "2", "3"], "orgao": ["MINISTERIO DA DEFESA", "Ministério da Defesa", "Ibama"],
                        "orgao_superior": ["Sem informação"] * 3, "servidores": [2820, 4, 10]})
    c = siape.consolidar(org)
    assert c.to_dict("records")[0] == {"cod_org": "1", "orgao": "MINISTERIO DA DEFESA",
                                       "orgao_superior": "Sem informação", "servidores": 2824}
    assert len(c) == 2


def test_no_escopo_tira_estatais_militares_e_cedidos():
    nomes = ["Companhia Docas do Rio de Janeiro", "VALEC Engenharia, Construções e Ferrovias S.A.",
             "Eletrobras - Centrais Elétricas Brasileiras S.A - Holding", "Hospital Nossa Senhora da Conceição S/A",
             "Comando do Exército", "Prefeitura Municipal", "Defensoria Pública da União",
             "Ministério da Saúde", "Instituto Nacional do Seguro Social", "Fundação Oswaldo Cruz"]
    org = pd.DataFrame({"orgao": nomes, "servidores": 1})
    assert siape.no_escopo(org).orgao.tolist() == ["Ministério da Saúde", "Instituto Nacional do Seguro Social",
                                                   "Fundação Oswaldo Cruz"]


def test_alias_ignora_acentos_da_instituicao():
    org = pd.DataFrame({"cod_org": ["9"], "orgao": ["Fundação Nacional do Índio"]})
    c = siape.casar_orgaos(["Fundação Nacional dos Povos Índigenas"], org,
                           {"Fundação Nacional dos Povos Indígenas": "Fundação Nacional do Índio"})
    assert c.cod_org.tolist() == ["9"] and c.metodo.tolist() == ["manual"]
