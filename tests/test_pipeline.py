"""
Pipeline de atualização (bi/atualizar.py) rodando de ponta a ponta sobre os dados sintéticos.

A fixture ``base`` (conftest) executa ``atualizar.main --arquivo <zip sintético>`` uma vez; aqui se verifica
o resultado contra a "verdade" devolvida pelo gerador.
"""
import io
import sys
import urllib.error
import zipfile

import pandas as pd
import pytest

import atualizar


# ------------------------------------------------------------------------------------------- carga
def test_todas_as_linhas_validas_carregadas(con, verdade):
    assert con.execute("SELECT count(*) FROM matriculas").fetchone()[0] == verdade["linhas_validas"]


def test_linha_malformada_contabilizada(con, verdade):
    rej = con.execute("SELECT linhas_rejeitadas FROM historico_cargas").fetchone()[0]
    assert rej == verdade["linhas_malformadas"]


def test_tipos_e_datas(con):
    tipos = dict(con.execute("SELECT column_name, column_type FROM (DESCRIBE matriculas)").fetchall())
    assert tipos["dt_matricula"] == "TIMESTAMP" and tipos["dia_matricula"] == "DATE"
    assert tipos["idade"] == "SMALLINT" and tipos["concluiu"] == "BOOLEAN"
    assert con.execute("SELECT count(*) FROM matriculas WHERE dt_matricula IS NULL").fetchone()[0] == 0


def test_situacao_normalizada(con):
    valores = {r[0] for r in con.execute("SELECT DISTINCT situacao FROM matriculas").fetchall()}
    assert valores <= {"Concluída", "Desistente", "Reprovado", "Trancada", "Em andamento"}
    # "Não Concluído" da origem vira "Em andamento"; "Concluida" (sem acento) vira "Concluída"
    assert con.execute("SELECT count(*) FROM matriculas WHERE sit_matricula = 'Não Concluído' AND situacao <> 'Em andamento'").fetchone()[0] == 0
    assert con.execute("SELECT bool_and(concluiu = (situacao = 'Concluída')) FROM matriculas").fetchone()[0]


def test_faixa_etaria_e_idade_invalida(con, verdade):
    invalidas = sum(1 for r in verdade["registros"] if int(r["idade"]) < 14)
    assert invalidas > 0
    assert con.execute("SELECT count(*) FROM matriculas WHERE faixa_etaria = 'Não informada'").fetchone()[0] == invalidas


def test_municipios_ligados_ao_ibge_inclusive_grafias_antigas(con):
    # Açu, São Luiz e Governador Edison Lobão são grafias antigas tratadas por apelido
    r = dict(con.execute("""SELECT municipio_pessoa, any_value(cod_ibge) FROM matriculas
                        WHERE municipio_pessoa IN ('Açu', 'São Luiz', 'Governador Edison Lobão') GROUP BY 1""").fetchall())
    assert r == {"Açu": 2400208, "São Luiz": 1400605, "Governador Edison Lobão": 2104552}
    # município inexistente fica sem código; vazio também
    assert con.execute("SELECT count(cod_ibge) FROM matriculas WHERE municipio_pessoa = 'Cidade Fantasma'").fetchone()[0] == 0
    assert con.execute("SELECT count(*) FROM matriculas WHERE municipio_pessoa IS NULL AND regiao <> 'Não informada'").fetchone()[0] == 0


def test_capitais_marcadas(con):
    capitais = {r[0] for r in con.execute("SELECT municipio FROM ibge_municipio WHERE capital").fetchall()}
    assert capitais == {"Brasília", "São Paulo", "Natal", "São Luís", "Boa Vista", "Maceió"}


def test_ordem_pessoa_identifica_primeira_matricula(con, verdade):
    assert con.execute("SELECT count(*) FROM matriculas WHERE ordem_pessoa = 1").fetchone()[0] == verdade["pessoas"]
    # a 1ª matrícula de cada pessoa é a mais antiga
    erradas = con.execute("""SELECT count(*) FROM matriculas m
                         JOIN (SELECT codigo_pessoa, min(dt_matricula) AS t0 FROM matriculas GROUP BY 1) p USING (codigo_pessoa)
                         WHERE m.ordem_pessoa = 1 AND m.dt_matricula <> p.t0""").fetchone()[0]
    assert erradas == 0


def test_quintis_e_porte(con):
    q = con.execute("SELECT quintil_pib_pc, count(*) FROM ibge_municipio GROUP BY 1 ORDER BY 1").fetchall()
    assert [x[0] for x in q] == [1, 2, 3, 4, 5] and all(x[1] == 2 for x in q)
    assert con.execute("SELECT porte FROM ibge_municipio WHERE municipio = 'Assú'").fetchone()[0] == "2. 20 a 100 mil"


def test_dim_curso(con, verdade):
    df = pd.DataFrame(verdade["registros"])
    esperado = df.groupby("cod_curso").size().to_dict()
    obtido = dict(con.execute("SELECT cod_curso, total_matriculas FROM dim_curso").fetchall())
    assert obtido == esperado


def test_catalogo_ligado_pelo_nome(con):
    r = dict(con.execute("SELECT nome_curso, id_catalogo FROM cursos_completo").fetchall())
    assert r["Ética e Serviço Público"] == 4
    assert r["Gestão de Riscos – Básico!"] == 77          # pontuação diferente do catálogo
    assert r["Introdução à Libras"] == 11
    assert r["Programa Exclusivo de Formação Inicial"] is None or pd.isna(r["Programa Exclusivo de Formação Inicial"])


def test_catalogo_campos(con):
    lib = con.execute("""SELECT eixos_lista, eixo_principal, avaliacao_media, url, data_lancamento
                     FROM catalogo WHERE id_catalogo = 11""").fetchone()
    assert lib[0] == ["Diversidade, Inclusão e Equidade", "Educação e Docência"]
    assert lib[1] == "Diversidade, Inclusão e Equidade"
    assert lib[2] == 4.9
    assert lib[3] == "https://www.escolavirtual.gov.br/cursos/introducao-a-libras"
    assert str(lib[4]) == "2020-02-10"
    # curso sem avaliações: nota 0 da API vira vazio
    assert con.execute("SELECT avaliacao_media FROM catalogo WHERE id_catalogo = 99").fetchone()[0] is None


def test_historico_e_estado(con, verdade):
    h = con.execute("SELECT data_arquivo, linhas FROM historico_cargas").fetchall()
    assert h == [(f"{verdade['data_arquivo']:%Y%m%d}", verdade["linhas_validas"])]
    assert con.execute("SELECT sum(n) FROM historico_situacao").fetchone()[0] == verdade["linhas_validas"]


# ------------------------------------------------------------------------------------- robustez
def test_reprocessar_e_idempotente(base, verdade):
    import duckdb
    antes = duckdb.connect(str(base), read_only=True)
    n_antes, h_antes = antes.execute("SELECT count(*) FROM matriculas").fetchone()[0], antes.execute("SELECT count(*) FROM historico_cargas").fetchone()[0]
    antes.close()
    atualizar.reprocessar()
    depois = duckdb.connect(str(base), read_only=True)
    try:
        assert depois.execute("SELECT count(*) FROM matriculas").fetchone()[0] == n_antes
        assert depois.execute("SELECT count(*) FROM historico_cargas").fetchone()[0] == h_antes
        assert depois.execute("SELECT count(*) FROM cursos_completo WHERE no_catalogo").fetchone()[0] == 3
    finally:
        depois.close()


def test_falha_mantem_base_anterior(base, tmp_path, monkeypatch):
    """Um arquivo corrompido não pode destruir a base atual (troca atômica)."""
    mtime = base.stat().st_mtime
    ruim = tmp_path / "20261129_escolavirtual_dadosabertos_matriculas_utf8.rar"
    ruim.write_bytes(b"isto nao e um zip")
    monkeypatch.setattr(sys, "argv", ["atualizar.py", "--arquivo", str(ruim)])
    assert atualizar.main() == 1
    assert base.stat().st_mtime == mtime


def _zip(tmp_path, membros: dict) -> object:
    arq = tmp_path / "x.rar"
    with zipfile.ZipFile(arq, "w") as z:
        for nome, conteudo in membros.items():
            z.writestr(nome, conteudo)
    return arq


def test_extrair_rejeita_nome_inesperado(tmp_path):
    with pytest.raises(RuntimeError, match="Nome de arquivo inesperado"):
        atualizar.extrair_csv(_zip(tmp_path, {"../../malicioso.csv": "a|b\n"}))


def test_extrair_rejeita_varios_csv(tmp_path):
    with pytest.raises(RuntimeError, match="Esperava 1 CSV"):
        atualizar.extrair_csv(_zip(tmp_path, {"a.csv": "x", "b.csv": "y"}))


def test_carga_suspeita_e_abortada(tmp_path, monkeypatch, base):
    """Se menos de 95% das linhas forem lidas, a carga é abortada e a base atual mantida."""
    mtime = base.stat().st_mtime
    nome = "20261130_escolavirtual_dadosabertos_matriculas_utf8"
    cab = "|".join(atualizar.COLUNAS)
    corpo = "\n".join([cab] + ["lixo|sem|formato"] * 50) + "\n"
    arq = _zip(tmp_path, {f"{nome}.csv": corpo})
    arq = arq.rename(tmp_path / f"{nome}.rar")
    monkeypatch.setattr(sys, "argv", ["atualizar.py", "--arquivo", str(arq)])
    assert atualizar.main() == 1
    assert base.stat().st_mtime == mtime


# ------------------------------------------------------------------------- download (rede simulada)
class _Resposta(io.BytesIO):
    def __init__(self, dados: bytes, status: int = 200, headers: dict | None = None):
        super().__init__(dados)
        self.status, self.headers = status, headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def test_localizar_volta_dias_ate_achar(monkeypatch):
    chamadas = []

    def falso(url, metodo="GET", headers=None):
        chamadas.append(url)
        if len(chamadas) < 3:
            raise urllib.error.HTTPError(url, 404, "não", {}, None)
        return _Resposta(b"", headers={"Content-Length": "123", "ETag": '"abc"'})

    monkeypatch.setattr(atualizar, "requisicao", falso)
    data, url, cab = atualizar.localizar_arquivo_mais_recente()
    assert len(chamadas) == 3 and data in url and cab["etag"] == '"abc"'


def test_baixar_com_retomada(tmp_path, monkeypatch):
    conteudo = bytes(range(256)) * 40
    destino = tmp_path / "arquivo.rar"
    parcial = destino.with_suffix(".rar.part")
    parcial.write_bytes(conteudo[:1000])            # download anterior interrompido
    pedidos = []

    def falso(url, metodo="GET", headers=None):
        pedidos.append(headers)
        inicio = int(headers["Range"].split("=")[1].rstrip("-")) if headers and "Range" in headers else 0
        return _Resposta(conteudo[inicio:], status=206 if inicio else 200)

    monkeypatch.setattr(atualizar, "requisicao", falso)
    atualizar.baixar("http://exemplo/arquivo.rar", destino, len(conteudo))
    assert destino.read_bytes() == conteudo and not parcial.exists()
    assert pedidos[0] == {"Range": "bytes=1000-"}


def test_mesmo_etag_nao_recarrega(base, monkeypatch):
    mtime = base.stat().st_mtime
    monkeypatch.setattr(atualizar, "localizar_arquivo_mais_recente",
                        lambda: ("20261128", "http://exemplo", {"etag": '"igual"', "content-length": "1"}))
    monkeypatch.setattr(atualizar, "ler_estado", lambda: {"etag": "igual"})
    chamou = []
    monkeypatch.setattr(atualizar, "atualizar_referencias", lambda: chamou.append(True))
    monkeypatch.setattr(sys, "argv", ["atualizar.py"])
    assert atualizar.main() == 0
    assert chamou == [True] and base.stat().st_mtime == mtime   # só o catálogo é renovado
