"""
Controles de segurança (docs/SEGURANCA.md). Cada teste guarda um controle: se alguém o desfizer, a suíte acusa.

- rede: só HTTPS e domínios .gov.br (também em redirecionamentos), tetos de tamanho, ZIP sem "zip bomb";
- banco: conexões do painel sem acesso a arquivos/rede/extensões; Consulta SQL só com leitura e com limites;
- SQL do painel sempre parametrizado (valores do usuário nunca entram no texto);
- CSV exportado sem injeção de fórmula; campanhas com texto limpo, gravação atômica e concorrente;
- markdown escapado; agendador; configuração do Streamlit, do contêiner e do proxy.
"""
from __future__ import annotations

import datetime as dt
import io
import re
import threading
import tomllib
import zipfile

import duckdb
import pandas as pd
import pytest

import agendador
import atualizar
import nucleo as nc
import rede
import seguranca as seg
from conftest import RAIZ


# ----------------------------------------------------------------------------------------- rede
@pytest.mark.parametrize("url", [
    "https://servicodados.ibge.gov.br/api/v1/localidades",
    "https://dadosabertos-download.cgu.gov.br/x.zip",
    "https://gov.br/",
])
def test_url_permitida(url):
    assert rede.validar_url(url) == url


@pytest.mark.parametrize("url", [
    "http://servicodados.ibge.gov.br/api",            # sem TLS
    "file:///etc/passwd",                             # arquivo local
    "ftp://download.inep.gov.br/x.zip",
    "https://exemplo.com/dados.csv",                  # fora do gov.br
    "https://gov.br.exemplo.com/",                    # sufixo enganoso
    "https://falsogov.br/",                           # não é subdomínio de gov.br
    "https://usuario:senha@dados.gov.br/",            # credenciais na URL
    "https://dados.gov.br:8443/",                     # porta não padrão
])
def test_url_recusada(url):
    with pytest.raises(rede.ErroRede):
        rede.validar_url(url)


def test_redirecionamento_para_fora_e_recusado():
    import urllib.request
    req = urllib.request.Request("https://portaldatransparencia.gov.br/x")
    with pytest.raises(rede.ErroRede):
        rede._Redirecionamento().redirect_request(req, None, 302, "Found", {}, "https://exemplo.com/malware.zip")


def test_abridor_so_conhece_https():
    tipos = {type(h).__name__ for h in rede._abridor().handlers}
    assert "HTTPSHandler" in tipos
    assert not tipos & {"FileHandler", "FTPHandler", "DataHandler", "HTTPHandler", "ProxyHandler"}


def test_copia_com_teto_de_tamanho():
    destino = io.BytesIO()
    assert rede.copiar_limitado(io.BytesIO(b"x" * 100), destino, limite=100) == 100
    with pytest.raises(rede.ErroRede):
        rede.copiar_limitado(io.BytesIO(b"x" * 101), io.BytesIO(), limite=100)


def test_zip_extrai_so_o_membro_pedido_e_recusa_bomba(tmp_path):
    arq = tmp_path / "a.zip"
    with zipfile.ZipFile(arq, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("../../fora/dados.csv", "a;b\n1;2\n")       # caminho malicioso dentro do ZIP
        z.writestr("bomba.csv", "0" * 5_000_000)                # compressão absurda
    destino = tmp_path / "saida.csv"
    rede.extrair_membro(arq, "../../fora/dados.csv", destino, limite=1000)
    assert destino.read_text() == "a;b\n1;2\n" and not (tmp_path.parent / "fora").exists()
    with pytest.raises(rede.ErroRede, match="compressão"):
        rede.extrair_membro(arq, "bomba.csv", tmp_path / "b.csv", limite=10_000_000)
    with pytest.raises(rede.ErroRede, match="limite"):
        rede.extrair_membro(arq, "bomba.csv", tmp_path / "b.csv", limite=1000)


# ----------------------------------------------------------------------------------------- banco
def test_conexao_do_painel_sem_acesso_externo(base, tmp_path):
    alvo = tmp_path / "vazou.csv"
    with seg.conectar_leitura(nc.DB) as con:
        assert con.execute("SELECT count(*) FROM matriculas").fetchone()[0] > 0
        for sql in (f"SELECT * FROM read_csv('{(RAIZ / 'LICENSE').as_posix()}')",
                    f"COPY (SELECT 1) TO '{alvo.as_posix()}'",
                    "INSTALL httpfs", "LOAD httpfs",
                    "SET enable_external_access = true"):
            with pytest.raises(duckdb.Error):
                con.execute(sql)
    assert not alvo.exists()


def test_consultas_cacheadas_do_painel_usam_conexao_blindada(base):
    with pytest.raises(duckdb.Error, match="(?i)permission|disabled"):
        nc.q(f"SELECT * FROM read_text('{(RAIZ / 'LICENSE').as_posix()}')")


@pytest.mark.parametrize("sql", [
    "SELECT 1", "  select ano, count(*) from matriculas group by 1 ; ", "WITH a AS (SELECT 1 x) SELECT * FROM a",
    "DESCRIBE matriculas", "EXPLAIN SELECT 1",
])
def test_consulta_livre_aceita_leitura(sql):
    assert seg.validar_consulta(sql)


@pytest.mark.parametrize("sql,motivo", [
    ("", "Escreva"),
    ("SELECT 1; SELECT 2", "uma instrução"),
    ("DROP TABLE matriculas", "leitura"),
    ("CREATE TABLE x AS SELECT 1", "leitura"),
    ("INSERT INTO matriculas SELECT * FROM matriculas", "leitura"),
    ("COPY matriculas TO 'x.csv'", "leitura"),
    ("ATTACH 'outra.db'", "leitura"),
    ("PRAGMA database_list", "leitura"),
    ("SET threads = 1", "leitura"),
    ("INSTALL httpfs", "leitura"),
    ("SELECT * FROM duckdb_settings()", "configuração"),
    ("SELECT current_setting('memory_limit')", "configuração"),
    ("SELECT 1 " + "-" * seg.LIMITE_TEXTO_SQL, "longa"),
])
def test_consulta_livre_recusa(sql, motivo):
    with pytest.raises(seg.ConsultaRecusada, match=motivo):
        seg.validar_consulta(sql)


def test_consulta_livre_executa_com_limites(base):
    df, cortado = seg.executar_consulta(nc.DB, "SELECT * FROM matriculas", limite_linhas=10)
    assert len(df) == 10 and cortado
    df, cortado = seg.executar_consulta(nc.DB, "SELECT count(*) AS n FROM matriculas")
    assert len(df) == 1 and not cortado
    with pytest.raises(duckdb.Error):        # leitura de arquivo barrada pela conexão, mesmo sendo SELECT
        seg.executar_consulta(nc.DB, f"SELECT * FROM read_csv('{(RAIZ / 'LICENSE').as_posix()}')")


def test_consulta_livre_interrompida_pelo_tempo(base):
    lenta = "SELECT count(*) FROM range(100000000) a, range(100000) b WHERE a.range * b.range % 7 = 3"
    with pytest.raises(seg.ConsultaRecusada, match="interrompida"):
        seg.executar_consulta(nc.DB, lenta, tempo_maximo=1)


def test_sql_do_painel_nunca_contem_valores_do_usuario():
    malicioso = ["x' OR '1'='1", "'; DROP TABLE matriculas; --", "a\") UNION SELECT * FROM read_csv('/etc/passwd') --"]
    f = nc.Filtros(inicio=dt.date(2026, 1, 1), fim=dt.date(2026, 2, 1), ufs=malicioso, cursos=malicioso,
                   conteudistas=malicioso, tematicas=malicioso, eixos=malicioso, regioes=malicioso)
    sql, params = f.where(extra="cod_curso = ?")
    for valor in malicioso:
        assert valor not in sql
        assert params.count(valor) == 6
    assert sql.count("?") == len(params) + 1               # +1: o "?" do extra, preenchido pela página


def test_identificador_sql_do_pipeline():
    assert atualizar.identificador("matriculas_bruta") == "matriculas_bruta"
    for ruim in ("x; DROP TABLE y", "a b", "t--", "1abc", ""):
        with pytest.raises(ValueError):
            atualizar.identificador(ruim)


def test_opcoes_so_aceita_colunas_da_lista(base):
    with pytest.raises(ValueError):
        nc.opcoes("1; DROP TABLE matriculas", nc.versao_db())


# ----------------------------------------------------------------------------------------- CSV e textos
def test_csv_sem_injecao_de_formula():
    df = pd.DataFrame({"t": ["=HYPERLINK(\"http://x\")", "+1+1", "-cmd", "@SOMA(A1)", "\tx", "normal", "-12,5", "-3"],
                       "n": [1, -2, 3.5, 4, 5, 6, 7, 8]})
    bruto = seg.csv_seguro(df).decode("utf-8-sig")
    lido = pd.read_csv(io.StringIO(bruto), sep=";", dtype=str, keep_default_na=False)
    assert lido.t.tolist() == ["'=HYPERLINK(\"http://x\")", "'+1+1", "'-cmd", "'@SOMA(A1)", "'\tx", "normal",
                               "-12,5", "-3"]                                          # números negativos intactos
    assert lido.n[2] == "3,5"                                                           # vírgula decimal


def test_nucleo_exporta_pelo_csv_protegido():
    assert nc.csv_download(pd.DataFrame({"a": ["=1"]})).decode("utf-8-sig").splitlines()[1] == "'=1"
    for arq in (RAIZ / "bi" / "app_pages").glob("*.py"):
        assert ".to_csv(" not in arq.read_text(encoding="utf-8"), f"{arq.name} exporta CSV sem proteção"


def test_texto_limpo():
    assert seg.texto_limpo("  Campanha\n\tde\u202emaio\x00  ") == "Campanha de maio"
    assert len(seg.texto_limpo("x" * 500, 120)) == 120
    assert seg.texto_limpo(None) == ""


def test_markdown_escapado():
    s = seg.escapar_markdown("[clique](https://exemplo.com) ![img](https://exemplo.com/p.png) **x** <b>")
    assert "](" not in s.replace("\\](", "").replace("\\(", "") and "\\[" in s and "\\!" in s and "\\<" in s


# ----------------------------------------------------------------------------------------- campanhas
def test_campanha_salva_limpa_e_sem_formula(tmp_path):
    arq = tmp_path / "campanhas.csv"
    reg = nc.salvar_campanha("=HYPERLINK(\"http://x\",\"a\")\nlinha2", dt.date(2026, 5, 1), dt.date(2026, 5, 10),
                             "curso", ["Curso A; com ponto e vírgula", "Curso | B"], "desc\r\n=1+1", arquivo=arq)
    assert "\n" not in reg["nome"] and reg["valor_filtro"] == "Curso A; com ponto e vírgula | Curso / B"
    texto = arq.read_text(encoding="utf-8")
    assert "'=HYPERLINK" in texto and "\n=" not in texto and ";=" not in texto
    lida = nc.ler_campanhas(arq)
    assert len(lida) == 1 and lida.nome[0].startswith("=HYPERLINK")              # o painel mostra o texto original
    assert nc.valores_campanha(lida.valor_filtro[0]) == ["Curso A; com ponto e vírgula", "Curso / B"]


def test_campanha_validacoes(tmp_path):
    arq = tmp_path / "c.csv"
    with pytest.raises(ValueError):
        nc.salvar_campanha("   ", dt.date(2026, 1, 1), dt.date(2026, 1, 2), "todos", [], arquivo=arq)
    with pytest.raises(ValueError):
        nc.salvar_campanha("x", dt.date(2026, 1, 5), dt.date(2026, 1, 2), "todos", [], arquivo=arq)
    nc.salvar_campanha("x", dt.date(2026, 1, 1), dt.date(2026, 1, 2), "tipo-inventado", ["a"], arquivo=arq)
    assert nc.ler_campanhas(arq).tipo_filtro[0] == "todos"


def test_excluir_remove_so_a_campanha_certa(tmp_path):
    arq = tmp_path / "c.csv"
    arq.write_text("# comentário preservado\nnome;inicio;fim;tipo_filtro;valor_filtro;descricao\n", encoding="utf-8")
    for nome in ("Maio", "Maio estendida", "Junho"):
        nc.salvar_campanha(nome, dt.date(2026, 5, 1), dt.date(2026, 5, 31), "todos", [], arquivo=arq)
    camps = nc.ler_campanhas(arq)
    assert nc.excluir_campanha(camps.iloc[0], arquivo=arq)           # "Maio" (antes apagava por prefixo)
    assert nc.ler_campanhas(arq).nome.tolist() == ["Maio estendida", "Junho"]
    assert arq.read_text(encoding="utf-8").startswith("# comentário preservado")
    assert not nc.excluir_campanha(camps.iloc[0], arquivo=arq)       # já não existe


def test_campanhas_gravadas_em_paralelo_nao_se_perdem(tmp_path):
    arq = tmp_path / "c.csv"
    fios = [threading.Thread(target=nc.salvar_campanha, args=(f"C{i}", dt.date(2026, 1, 1), dt.date(2026, 1, 2),
                                                                "todos", []), kwargs={"arquivo": arq}) for i in range(20)]
    for t in fios:
        t.start()
    for t in fios:
        t.join()
    assert sorted(nc.ler_campanhas(arq).nome) == sorted(f"C{i}" for i in range(20))


def test_arquivo_de_campanhas_gigante_e_ignorado(tmp_path):
    arq = tmp_path / "c.csv"
    arq.write_text("nome;inicio;fim\n" + "x;2026-01-01;2026-01-02\n" * 60_000, encoding="utf-8")
    assert nc.ler_campanhas(arq).empty


# ----------------------------------------------------------------------------------------- agendador
def test_agendador_proxima_execucao():
    hora = agendador.ler_hora("07:00")
    assert agendador.proxima_execucao(dt.datetime(2026, 12, 2, 6, 59), hora) == dt.datetime(2026, 12, 2, 7, 0)
    assert agendador.proxima_execucao(dt.datetime(2026, 12, 2, 7, 0), hora) == dt.datetime(2026, 12, 3, 7, 0)
    assert agendador.proxima_execucao(dt.datetime(2026, 12, 31, 23, 0), hora) == dt.datetime(2027, 1, 1, 7, 0)
    for ruim in ("7h", "24:00", "07:60", "07:00; rm -rf /"):
        with pytest.raises(ValueError):
            agendador.ler_hora(ruim)


# ----------------------------------------------------------------------------------------- configuração
def test_streamlit_configurado_com_seguranca():
    cfg = tomllib.loads((RAIZ / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    srv = cfg["server"]
    assert srv["enableXsrfProtection"] and srv["enableCORS"] and srv["enableAgentApi"] is False
    assert srv["maxUploadSize"] <= 1 and cfg["browser"]["gatherUsageStats"] is False
    assert srv["address"] == "127.0.0.1"                                    # uso local: só esta máquina
    fontes = [cfg["theme"]["font"], cfg["theme"]["headingFont"]] + [f["url"] for f in cfg["theme"].get("fontFaces", [])]
    assert not any("http" in f for f in fontes), "fontes devem ser servidas pelo próprio painel"
    for f in cfg["theme"].get("fontFaces", []):
        assert (RAIZ / "bi" / f["url"].removeprefix("app/")).exists()


def test_conteiner_endurecido():
    dockerfile = (RAIZ / "Dockerfile").read_text(encoding="utf-8")
    assert "USER 10001:10001" in dockerfile and "--require-hashes" in dockerfile and "HEALTHCHECK" in dockerfile
    assert "@sha256:" in dockerfile and "STREAMLIT_CLIENT_SHOW_ERROR_DETAILS=none" in dockerfile
    compose = (RAIZ / "compose.yaml").read_text(encoding="utf-8")
    assert compose.count("read_only: true") >= 2 and compose.count("cap_drop: [ALL]") >= 2
    assert "no-new-privileges:true" in compose and "internal: true" in compose
    assert ":/dados:ro" in compose                                         # painel não grava na base
    assert '"${BI_EVG_ENDERECO:-127.0.0.1}' in compose                     # porta só local por padrão
    lock = (RAIZ / "docker" / "requirements.lock").read_text(encoding="utf-8")
    pacotes = [lin for lin in lock.splitlines() if "==" in lin and not lin.startswith("#")]
    assert pacotes and lock.count("--hash=sha256:") >= len(pacotes)        # todo pacote com hash
    ignorar = (RAIZ / ".dockerignore").read_text(encoding="utf-8").splitlines()
    assert ignorar[ignorar.index("*")] == "*" and "!data/" not in ignorar


def test_proxy_com_cabecalhos_de_seguranca():
    conf = (RAIZ / "docker" / "nginx" / "default.conf").read_text(encoding="utf-8")
    for cab in ("Content-Security-Policy", "X-Frame-Options", "X-Content-Type-Options", "Referrer-Policy",
                "Permissions-Policy", "server_tokens off", "limit_req", "client_max_body_size 1m"):
        assert cab in conf, cab
    assert "frame-ancestors 'self'" in conf and "object-src 'none'" in conf
    assert "connect-src 'self';" in conf                                    # WebSocket só para a própria origem


def test_integracao_continua_com_acoes_fixadas():
    ci = (RAIZ / ".github" / "workflows" / "testes.yml").read_text(encoding="utf-8")
    usos = [lin.split("uses:", 1)[1].split()[0] for lin in ci.splitlines() if "uses:" in lin]
    assert usos and all(re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", u) for u in usos), usos
    assert "permissions:\n  contents: read" in ci and "bandit" in ci and "pip_audit" in ci
