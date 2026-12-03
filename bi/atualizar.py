"""
Atualiza a base local (DuckDB) com o snapshot diário de matrículas da Escola Virtual.Gov.

Uso:
    python bi/atualizar.py            # baixa o arquivo mais recente e recarrega a base
    python bi/atualizar.py --forcar   # recarrega mesmo que o arquivo não tenha mudado
    python bi/atualizar.py --arquivo caminho.rar   # carrega um arquivo já baixado
    python bi/atualizar.py --reprocessar  # refaz IBGE/colunas analíticas sem baixar nada
    python bi/atualizar.py --referencias  # atualiza catálogo, IBGE, INEP e SIAPE (sem recarregar matrículas)

Observações:
- O arquivo publicado tem extensão .rar, mas é um ZIP64 contendo um único CSV (separador "|").
- Cada arquivo é um snapshot COMPLETO (todas as matrículas desde o início), então a carga
  substitui a tabela inteira. Um histórico resumido de cada carga é mantido.
- A base nova é montada em um arquivo temporário e só substitui a atual se tudo der certo.
- Conteudistas: grafias padronizadas por ``tabelas/conteudistas_padronizacao.csv``; em curso que tem a Enap e
  um parceiro, prevalece o parceiro (com mais de um, o de mais matrículas). O nome original fica em ``conteudista_original``.
- Referências externas: IBGE (``ibge.py``), catálogo (``catalogo.py``), acesso digital das escolas públicas por
  município (Censo Escolar/INEP, ``inep.py``) e servidores do Executivo Federal por órgão (SIAPE, ``siape.py``).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import os
import re
import shutil
import sys
import time
import urllib.error
import zipfile
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parent))   # permite rodar como script: python bi/atualizar.py
import rede  # noqa: E402
from config import (  # noqa: E402,F401
    ARQ_PADRONIZACAO,
    ARQ_TRAVA,
    CONTEUDISTA_ENAP,
    DADOS,
    DB,
    DB_BUILD,
    DIR_DOWNLOAD,
    DIR_LOG,
    DIR_TMP,
    ESTADO,
    RAIZ,
)
from trava_carga import CargaEmAndamento, Trava  # noqa: E402

URL_BASE = "https://dadosaberto.evg.gov.br/"
PADRAO_NOME = "{data}_escolavirtual_dadosabertos_matriculas_utf8.rar"
DIAS_PARA_TRAS = 7          # quantos dias voltar procurando o arquivo mais recente
MANTER_DOWNLOADS = 2        # quantos .rar antigos manter em disco
#: Memória máxima do DuckDB na carga (variável BI_EVG_MEMORIA, ex.: "6GB"; no contêiner, abaixo do limite dele).
MEMORIA_DUCKDB = os.environ.get("BI_EVG_MEMORIA", "8GB")
if not re.fullmatch(r"\d{1,4}(\.\d+)?\s?[KMGT]i?B", MEMORIA_DUCKDB):
    raise SystemExit(f"BI_EVG_MEMORIA inválida: {MEMORIA_DUCKDB!r} (use, por exemplo, 6GB)")
#: Maior CSV de matrículas aceito na extração (o real tem ~12 GB): acima disso, o arquivo é suspeito.
LIMITE_CSV = 60 * 1024**3

COLUNAS = [
    "cod_matricula", "dt_matricula", "cod_curso", "nome_curso", "cod_turma", "nome_turma",
    "modalidade_turma", "carga_horaria", "dt_inicio_insc", "dt_fim_insc", "dt_inicio", "dt_fim",
    "conteudista", "tematica", "sit_matricula", "codigo_pessoa", "sexo", "idade", "deficiencia",
    "raca", "nacionalidade", "uf_pessoa", "municipio_pessoa", "instituicao", "poder", "esfera",
    "uf_servidor", "municipio_servidor",
]

log = logging.getLogger("atualizar")


# ----------------------------------------------------------------------------- utilidades
def configurar_log() -> None:
    """Log em arquivo mensal (data/logs/atualizar_AAAAMM.log) e no console."""
    DIR_LOG.mkdir(parents=True, exist_ok=True)
    arq = DIR_LOG / f"atualizar_{dt.date.today():%Y%m}.log"
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S")
    for h in list(log.handlers):   # chamadas repetidas (ex.: testes) não duplicam as mensagens
        log.removeHandler(h)
        h.close()
    for h in (logging.FileHandler(arq, encoding="utf-8"), logging.StreamHandler(sys.stdout)):
        h.setFormatter(fmt)
        log.addHandler(h)
    log.setLevel(logging.INFO)


def ler_estado() -> dict:
    """
    Lê data/estado.json: ETag e data do último arquivo carregado (``atualizado_em``) e o momento da última
    verificação bem-sucedida da fonte, com ou sem arquivo novo (``verificado_em``).
    """
    if ESTADO.exists():
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    return {}


def salvar_estado(estado: dict) -> None:
    """Grava data/estado.json após uma carga bem-sucedida."""
    ESTADO.write_text(json.dumps(estado, indent=2, ensure_ascii=False), encoding="utf-8")


def requisicao(url: str, metodo: str = "GET", headers: dict | None = None):
    """Abre uma URL pela política de rede do projeto (:mod:`rede`: só HTTPS e domínios .gov.br, com timeout)."""
    return rede.abrir(url, metodo, headers, timeout=60)


# ----------------------------------------------------------------------------- download
def localizar_arquivo_mais_recente() -> tuple[str, str, dict]:
    """Procura, de hoje para trás, o primeiro arquivo publicado. Retorna (data, url, cabeçalhos)."""
    hoje = dt.date.today()
    for i in range(DIAS_PARA_TRAS + 1):
        data = (hoje - dt.timedelta(days=i)).strftime("%Y%m%d")
        url = URL_BASE + PADRAO_NOME.format(data=data)
        try:
            with requisicao(url, "HEAD") as r:
                cab = {k.lower(): v for k, v in r.headers.items()}
                log.info("Arquivo encontrado: %s (%.2f GB)", url, int(cab.get("content-length", 0)) / 1e9)
                return data, url, cab
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                log.info("Não publicado: %s (HTTP %s)", data, e.code)
                continue
            raise
    raise RuntimeError(f"Nenhum arquivo encontrado nos últimos {DIAS_PARA_TRAS} dias")


def baixar(url: str, destino: Path, tamanho_esperado: int, tentativas: int = 5) -> None:
    """Download com retomada (HTTP Range) e verificação de tamanho."""
    if destino.exists() and destino.stat().st_size == tamanho_esperado:
        log.info("Arquivo já baixado: %s", destino.name)
        return
    parcial = destino.with_suffix(destino.suffix + ".part")
    for tentativa in range(1, tentativas + 1):
        try:
            inicio = parcial.stat().st_size if parcial.exists() else 0
            headers = {"Range": f"bytes={inicio}-"} if inicio else {}
            with requisicao(url, headers=headers) as r:
                if inicio and r.status != 206:      # servidor ignorou o Range: recomeça
                    inicio = 0
                modo = "ab" if inicio else "wb"
                baixado, ultimo_log = inicio, time.time()
                with open(parcial, modo) as f:
                    while bloco := r.read(8 * 1024 * 1024):
                        f.write(bloco)
                        baixado += len(bloco)
                        if baixado > tamanho_esperado:      # servidor mandando mais que o anunciado
                            raise rede.ErroRede("download maior que o tamanho anunciado")
                        if time.time() - ultimo_log > 30:
                            log.info("  baixando... %.1f%%", 100 * baixado / tamanho_esperado)
                            ultimo_log = time.time()
            if parcial.stat().st_size == tamanho_esperado:
                os.replace(parcial, destino)
                log.info("Download concluído: %s", destino.name)
                return
            log.warning("Tamanho divergente após download (%s de %s)", parcial.stat().st_size, tamanho_esperado)
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            log.warning("Falha no download (tentativa %s/%s): %s", tentativa, tentativas, e)
        time.sleep(min(60, 5 * tentativa))
    raise RuntimeError("Não foi possível concluir o download")


def extrair_csv(arquivo_zip: Path) -> Path:
    """Extrai o único CSV do ZIP para data/tmp (nome sanitizado, sem caminhos)."""
    DIR_TMP.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(arquivo_zip) as z:
        membros = [m for m in z.infolist() if m.filename.lower().endswith(".csv")]
        if len(membros) != 1:
            raise RuntimeError(f"Esperava 1 CSV no arquivo, encontrei {len(membros)}")
        m = membros[0]
        nome = Path(m.filename).name
        if not re.fullmatch(r"\d{8}_escolavirtual_dadosabertos_matriculas_utf8\.csv", nome):
            raise RuntimeError(f"Nome de arquivo inesperado dentro do ZIP: {m.filename!r}")
        destino = DIR_TMP / nome
        livre = shutil.disk_usage(DIR_TMP).free
        if livre < m.file_size * 2.2:
            raise RuntimeError(f"Espaço em disco insuficiente: {livre/1e9:.1f} GB livres")
        log.info("Extraindo %s (%.2f GB)...", nome, m.file_size / 1e9)
    rede.extrair_membro(arquivo_zip, m.filename, destino, LIMITE_CSV)
    return destino


# ----------------------------------------------------------------------------- carga
SQL_CARGA = """
CREATE TABLE matriculas_bruta AS
SELECT
    cod_matricula,
    TRY_CAST(dt_matricula AS TIMESTAMP)        AS dt_matricula,
    CAST(TRY_CAST(dt_matricula AS TIMESTAMP) AS DATE) AS dia_matricula,
    cod_curso, nome_curso, cod_turma, nome_turma, modalidade_turma,
    TRY_CAST(replace(carga_horaria, ',', '.') AS DOUBLE) AS carga_horaria,
    TRY_CAST(dt_inicio_insc AS DATE)           AS dt_inicio_insc,
    TRY_CAST(dt_fim_insc AS DATE)              AS dt_fim_insc,
    TRY_CAST(dt_inicio AS TIMESTAMP)           AS dt_inicio,
    TRY_CAST(dt_fim AS TIMESTAMP)              AS dt_fim,
    conteudista, tematica, sit_matricula, codigo_pessoa, sexo,
    TRY_CAST(idade AS SMALLINT)                AS idade,
    deficiencia, raca, nacionalidade, uf_pessoa, municipio_pessoa,
    instituicao, poder, esfera, uf_servidor, municipio_servidor
FROM read_csv(?, delim='|', header=true, quote='"', escape='"', nullstr='',
              columns={cols}, strict_mode=false, ignore_errors=true,
              parallel=true);
"""

COLUNAS_TIPADAS = """cod_matricula, dt_matricula, dia_matricula, cod_curso, nome_curso, cod_turma, nome_turma,
    modalidade_turma, carga_horaria, dt_inicio_insc, dt_fim_insc, dt_inicio, dt_fim, conteudista, tematica,
    sit_matricula, codigo_pessoa, sexo, idade, deficiencia, raca, nacionalidade, uf_pessoa, municipio_pessoa,
    instituicao, poder, esfera, uf_servidor, municipio_servidor"""

# Nomes de município na base da EVG que diferem da grafia atual do IBGE
APELIDOS_MUNICIPIO = [
    ("RN", "Açu", "Assú"),
    ("RN", "Arês", "Arez"),
    ("RR", "São Luiz", "São Luiz do Anauá"),
    ("MA", "Governador Edison Lobão", "Ribeirãozinho do Maranhão"),
]

NORM = "regexp_replace(lower(strip_accents({})), '[^a-z0-9]', '', 'g')"

# Códigos IBGE das 27 capitais (conferidos contra os nomes da API de Localidades)
CAPITAIS = [1100205, 1200401, 1302603, 1400100, 1501402, 1600303, 1721000, 2111300, 2211001, 2304400, 2408102,
            2507507, 2611606, 2704302, 2800308, 2927408, 3106200, 3205309, 3304557, 3550308, 4106902, 4205407,
            4314902, 5002704, 5103403, 5208707, 5300108]

SQL_CATALOGO = """
CREATE OR REPLACE TABLE catalogo AS
WITH csv AS (
    SELECT * FROM read_csv('{arq}', delim='|', header=true, quote='"', all_varchar=true, strict_mode=false)
), api AS (
    SELECT * FROM read_csv('{arq_api}', delim='|', header=true, quote='"', all_varchar=true, strict_mode=false)
)
SELECT TRY_CAST(c."ID do Curso" AS INTEGER)                                    AS id_catalogo,
       trim(c."Nome do Curso")                                                 AS nome,
       c."Eixos Temáticos"                                                     AS eixos,
       list_filter(list_transform(string_split(coalesce(c."Eixos Temáticos", ''), '/'), lambda x: trim(x)),
                   lambda x: x <> '')                                               AS eixos_lista,
       coalesce(nullif(trim(split_part(c."Eixos Temáticos", '/', 1)), ''), '(sem eixo)') AS eixo_principal,
       c."Competências"                                                        AS competencia,
       c."Certificador"                                                        AS certificador,
       c."Conteudista"                                                         AS conteudista_catalogo,
       TRY_CAST(replace(c."Carga Horária (h)", ',', '.') AS DOUBLE)            AS carga_horaria_catalogo,
       TRY_CAST(c."Disponibilidade (Dias)" AS INTEGER)                         AS disponibilidade_dias,
       c."Tipo de Oferta"                                                      AS tipo_oferta,
       c."Apresentação"                                                        AS apresentacao,
       c."Público-Alvo"                                                        AS publico_alvo,
       c."Conteúdo Programático"                                               AS conteudo,
       TRY_CAST(TRY_STRPTIME(c."Data de Lançamento", '%d/%m/%y') AS DATE)      AS data_lancamento,
       a.tx_idioma                                                             AS idioma,
       CASE WHEN TRY_CAST(a.total_avaliacoes AS INTEGER) > 0
            THEN TRY_CAST(a.media_avaliacao AS DOUBLE) END                     AS avaliacao_media,
       TRY_CAST(a.total_avaliacoes AS INTEGER)                                 AS avaliacoes,
       CASE WHEN regexp_full_match(a.tx_slug, '[A-Za-z0-9_-]{{1,200}}')         -- só identificador seguro no link
            THEN 'https://www.escolavirtual.gov.br/cursos/' || a.tx_slug END   AS url,
       {norm} AS chave_nome
FROM csv c LEFT JOIN api a ON TRY_CAST(a.id_curso AS INTEGER) = TRY_CAST(c."ID do Curso" AS INTEGER);

-- Ligação curso da base de matrículas (código anonimizado) -> catálogo, pelo nome normalizado.
-- Nomes repetidos no catálogo: fica o de lançamento mais recente.
CREATE OR REPLACE TABLE curso_catalogo AS
SELECT d.cod_curso, c.id_catalogo
FROM dim_curso d
JOIN (SELECT chave_nome, arg_max(id_catalogo, coalesce(data_lancamento, DATE '1900-01-01')) AS id_catalogo
      FROM catalogo GROUP BY 1) c ON c.chave_nome = {norm_d};

CREATE OR REPLACE VIEW cursos_completo AS
SELECT d.*, c.id_catalogo, c.eixos, c.eixos_lista,
       coalesce(c.eixo_principal, '(fora do catálogo)') AS eixo_principal,
       c.competencia, c.certificador, c.disponibilidade_dias, c.tipo_oferta, c.publico_alvo, c.apresentacao,
       c.data_lancamento, c.idioma, c.avaliacao_media, c.avaliacoes, c.url,
       c.id_catalogo IS NOT NULL AS no_catalogo
FROM dim_curso d LEFT JOIN curso_catalogo USING (cod_curso) LEFT JOIN catalogo c USING (id_catalogo);
"""

SQL_IBGE = """
CREATE OR REPLACE TABLE ibge_municipio AS
SELECT *,
       ntile(5) OVER (ORDER BY pib_per_capita) AS quintil_pib_pc,
       CASE WHEN populacao < 20000 THEN '1. Até 20 mil'
            WHEN populacao < 100000 THEN '2. 20 a 100 mil'
            WHEN populacao < 500000 THEN '3. 100 a 500 mil'
            ELSE '4. Mais de 500 mil' END AS porte,
       cod_ibge IN ({capitais}) AS capital,
       {norm_mun} AS chave_nome
FROM read_csv('{arq_mun}', header=true);

CREATE OR REPLACE TABLE ibge_uf AS
SELECT uf, any_value(uf_nome) AS uf_nome, any_value(regiao) AS regiao,
       any_value(cod_ibge // 100000)::INT AS cod_uf,
       sum(populacao) AS populacao, sum(populacao_censo2022) AS populacao_censo2022,
       sum(pib_mil_reais) * 1000 / sum(populacao_censo2022) AS pib_per_capita,
       count(*) AS municipios, any_value(ano_populacao) AS ano_populacao, any_value(ano_pib) AS ano_pib
FROM ibge_municipio GROUP BY uf;

CREATE OR REPLACE TABLE ibge_raca_uf AS
SELECT u.uf, r.raca, r.populacao
FROM read_csv('{arq_raca}', header=true) r JOIN ibge_uf u ON u.cod_uf = r.cod_uf
WHERE r.raca <> 'Total';
"""

def ler_padronizacao(arquivo: Path | None = None) -> list[tuple[str, str]]:
    """
    Lê ``tabelas/conteudistas_padronizacao.csv`` (``de;para``; ``#`` = comentário). Encadeamentos (A→B, B→C) viram
    A→C; linhas com ``de == para`` ou incompletas são ignoradas. Sem arquivo, devolve lista vazia.
    """
    arquivo = arquivo or ARQ_PADRONIZACAO
    if not arquivo.exists():
        return []
    mapa: dict[str, str] = {}
    for i, linha in enumerate(arquivo.read_text(encoding="utf-8-sig").splitlines()):
        linha = linha.strip()
        if not linha or linha.startswith("#") or (i == 0 and linha.lower().replace(" ", "") == "de;para"):
            continue
        partes = [p.strip() for p in linha.split(";")]
        if len(partes) >= 2 and partes[0] and partes[1] and partes[0] != partes[1]:
            mapa[partes[0]] = partes[1]
    for de in list(mapa):
        destino, vistos = mapa[de], {de}
        while destino in mapa and destino not in vistos:     # segue a cadeia, sem ciclos
            vistos.add(destino)
            destino = mapa[destino]
        mapa[de] = destino
    return sorted((de, para) for de, para in mapa.items() if de != para)


def identificador(nome: str) -> str:
    """Nome de tabela/coluna gerado pelo próprio código: só letras, dígitos e ``_`` (nunca vem do usuário)."""
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", nome):
        raise ValueError(f"identificador SQL inválido: {nome!r}")
    return nome


def tratar_conteudistas(con: duckdb.DuckDBPyConnection, tabela: str,
                        padronizacao: list[tuple[str, str]] | None = None, enap: str = CONTEUDISTA_ENAP) -> None:
    """
    Trata a coluna ``conteudista`` de ``tabela`` (recriada no lugar) e acrescenta ``conteudista_original``:

    1. padroniza as grafias de :func:`ler_padronizacao` (ex.: duas grafias da FUNDACENTRO viram uma);
    2. em curso que tem a Enap e outro(s) conteudista(s) (já padronizados), as matrículas atribuídas à Enap
       passam para o outro; havendo mais de um, para o de mais matrículas no curso.
    """
    tabela = identificador(tabela)
    pad = ler_padronizacao() if padronizacao is None else padronizacao
    # valores vindos de arquivo entram como PARÂMETROS (tabela temporária), nunca no texto do SQL
    con.execute("CREATE OR REPLACE TEMP TABLE _padronizacao (de VARCHAR, para VARCHAR)")
    if pad:
        con.executemany("INSERT INTO _padronizacao VALUES (?, ?)", [list(x) for x in pad])
    sql = f"""
        CREATE OR REPLACE TABLE {tabela} AS
        WITH p AS (SELECT b.*, coalesce(pad.para, b.conteudista) AS cont_pad
                   FROM {tabela} b LEFT JOIN _padronizacao pad ON pad.de = b.conteudista),
        outro AS (
            SELECT cod_curso, arg_max(cont_pad, n) FILTER (WHERE cont_pad <> $enap) AS outro
            FROM (SELECT cod_curso, cont_pad, count(*) AS n FROM p WHERE cont_pad IS NOT NULL GROUP BY 1, 2)
            GROUP BY 1
            HAVING bool_or(cont_pad = $enap) AND count(*) >= 2)
        SELECT p.* EXCLUDE (cont_pad) REPLACE (
                   CASE WHEN p.cont_pad = $enap AND o.outro IS NOT NULL THEN o.outro ELSE p.cont_pad END AS conteudista),
               p.conteudista AS conteudista_original
        FROM p LEFT JOIN outro o USING (cod_curso)"""  # nosec B608  # tabela validada por identificador()
    con.execute(sql, {"enap": enap})
    con.execute("DROP TABLE _padronizacao")
    sql = f"""SELECT count(*) FILTER (WHERE conteudista IS DISTINCT FROM conteudista_original),
                     count(DISTINCT cod_curso) FILTER (WHERE conteudista_original = $enap AND conteudista <> $enap)
              FROM {tabela}"""  # nosec B608  # tabela validada por identificador()
    n = con.execute(sql, {"enap": enap}).fetchone()
    log.info("Conteudistas: %s matrículas ajustadas; %s cursos deixaram de ser atribuídos à Enap", n[0], n[1])


SQL_ENRIQUECER = """
CREATE OR REPLACE TABLE matriculas AS
WITH apelidos(uf, de, para) AS (VALUES {apelidos}),
base AS (
    SELECT b.*, coalesce(a.para, b.municipio_pessoa) AS municipio_ibge
    FROM {origem} b LEFT JOIN apelidos a ON a.uf = b.uf_pessoa AND a.de = b.municipio_pessoa
)
SELECT
    {colunas}, conteudista_original,
    year(dia_matricula)::SMALLINT                         AS ano,
    date_trunc('month', dia_matricula)::DATE              AS mes,
    hour(dt_matricula)::TINYINT                           AS hora,
    isodow(dia_matricula)::TINYINT                        AS dia_semana,
    CASE WHEN idade IS NULL OR idade < 14 OR idade > 100 THEN 'Não informada'
         WHEN idade < 18 THEN '14 a 17' WHEN idade < 25 THEN '18 a 24' WHEN idade < 35 THEN '25 a 34'
         WHEN idade < 45 THEN '35 a 44' WHEN idade < 55 THEN '45 a 54' WHEN idade < 65 THEN '55 a 64'
         ELSE '65 ou mais' END                            AS faixa_etaria,
    CASE lower(strip_accents(sit_matricula))
         WHEN 'concluida' THEN 'Concluída' WHEN 'concluido' THEN 'Concluída'
         WHEN 'desistente' THEN 'Desistente' WHEN 'reprovado' THEN 'Reprovado'
         WHEN 'trancada' THEN 'Trancada' WHEN 'nao concluido' THEN 'Em andamento'
         ELSE coalesce(sit_matricula, 'Não informada') END AS situacao,
    lower(strip_accents(sit_matricula)) IN ('concluida', 'concluido') AS concluiu,
    CASE WHEN esfera IS NOT NULL OR poder IS NOT NULL OR instituicao IS NOT NULL
         THEN 'Servidor público' ELSE 'Sem vínculo informado' END AS vinculo,
    coalesce(u.regiao, CASE WHEN uf_pessoa IS NULL THEN 'Não informada' ELSE 'Exterior/outros' END) AS regiao,
    m.cod_ibge, m.porte AS porte_municipio, m.quintil_pib_pc, d.faixa_digital,
    row_number() OVER (PARTITION BY codigo_pessoa ORDER BY dt_matricula, cod_matricula) AS ordem_pessoa
FROM base
LEFT JOIN ibge_uf u ON u.uf = base.uf_pessoa
LEFT JOIN ibge_municipio m ON m.uf = base.uf_pessoa AND m.chave_nome = {norm_base}
LEFT JOIN acesso_digital_municipio d ON d.cod_ibge = m.cod_ibge
ORDER BY dt_matricula;
"""

SQL_DERIVADAS = """
-- Dimensão de cursos (um registro por curso)
CREATE OR REPLACE TABLE dim_curso AS
SELECT cod_curso,
       arg_max(nome_curso, dt_matricula)   AS nome_curso,
       arg_max(tematica, dt_matricula)     AS tematica,
       arg_max(conteudista, dt_matricula)  AS conteudista,
       max(carga_horaria)                  AS carga_horaria,
       min(dia_matricula)                  AS primeira_matricula,
       max(dia_matricula)                  AS ultima_matricula,
       count(*)                            AS total_matriculas,
       count(DISTINCT cod_turma)           AS turmas
FROM matriculas GROUP BY cod_curso;

DROP TABLE IF EXISTS inscricoes_dia;
DROP TABLE IF EXISTS novos_alunos_dia;
"""


def montar_ibge(con: duckdb.DuckDBPyConnection, baixar: bool = True) -> None:
    """Cria as tabelas ibge_municipio, ibge_uf e ibge_raca_uf a partir do cache local (renovando-o se ``baixar``)."""
    import ibge  # mesmo diretório
    if baixar:
        try:
            ibge.atualizar(log=log.info)
        except Exception as e:  # noqa: BLE001
            if not (ibge.DIR / "municipios.csv").exists():
                raise
            log.warning("Não foi possível renovar os dados do IBGE (usando cache): %s", e)
    sql_path = lambda f: (ibge.DIR / f).as_posix().replace("'", "''")  # noqa: E731
    con.execute(SQL_IBGE.format(norm_mun=NORM.format("municipio"), arq_mun=sql_path("municipios.csv"),
                                arq_raca=sql_path("raca_uf_censo2022.csv"), capitais=",".join(map(str, CAPITAIS))))


def montar_acesso_digital(con: duckdb.DuckDBPyConnection, baixar: bool = True) -> None:
    """Tabela ``acesso_digital_municipio`` (Censo Escolar/INEP, ver ``inep.py``). Sem o arquivo, fica vazia."""
    import inep  # mesmo diretório
    if baixar:
        try:
            inep.atualizar(log=log.info)
        except Exception as e:  # noqa: BLE001
            log.warning("Censo Escolar (INEP) indisponível; acesso digital mantido do cache: %s", e)
    if inep.ARQ.exists():
        con.execute("CREATE OR REPLACE TABLE acesso_digital_municipio AS SELECT * FROM read_csv(?, header=true)",
                    [inep.ARQ.as_posix()])
    else:
        log.warning("Sem dados de acesso digital (data/inep): a faixa digital fica vazia.")
        con.execute("""CREATE OR REPLACE TABLE acesso_digital_municipio (cod_ibge BIGINT, escolas BIGINT, alunos BIGINT,
                       pct_internet_alunos DOUBLE, pct_banda_larga DOUBLE, pct_computador_alunos DOUBLE,
                       pct_laboratorio DOUBLE, indice_digital DOUBLE, faixa_digital VARCHAR, ano_censo BIGINT)""")


def montar_orgaos(con: duckdb.DuckDBPyConnection, baixar: bool = True) -> None:
    """
    Tabelas da página Esplanada (ver ``siape.py``): ``siape_orgao`` (servidores do Executivo Federal por órgão, com
    a natureza do órgão) e ``orgao_correspondencia`` (instituição informada na EVG → órgão). Exige ``matriculas``.
    """
    import pandas as pd

    import siape  # mesmo diretório
    if baixar:
        try:
            siape.atualizar(log=log.info)
        except Exception as e:  # noqa: BLE001
            log.warning("SIAPE indisponível; servidores por órgão mantidos do cache: %s", e)
    if siape.ARQ.exists():
        org = pd.read_csv(siape.ARQ, dtype={"cod_org": str})
    else:
        log.warning("Sem dados do SIAPE (data/siape): a adesão por órgão fica vazia.")
        org = pd.DataFrame({"cod_org": pd.Series(dtype=str), "orgao": pd.Series(dtype=str),
                            "orgao_superior": pd.Series(dtype=str), "servidores": pd.Series(dtype="int64"),
                            "referencia": pd.Series(dtype=str)})
    org = siape.consolidar(siape.no_escopo(org))
    org["tipo_orgao"] = org.orgao.map(siape.tipo_orgao) if len(org) else pd.Series(dtype=str)
    inst = [r[0] for r in con.execute("""SELECT DISTINCT instituicao FROM matriculas
                                         WHERE esfera = 'Federal' AND poder = 'Executivo' AND instituicao IS NOT NULL""").fetchall()]
    corr = siape.casar_orgaos(inst, org, siape.ler_aliases())
    con.register("org_df", org)
    con.register("corr_df", corr)
    con.execute("CREATE OR REPLACE TABLE siape_orgao AS SELECT * FROM org_df")
    con.execute("CREATE OR REPLACE TABLE orgao_correspondencia AS SELECT * FROM corr_df")
    con.unregister("org_df")
    con.unregister("corr_df")
    ok = int(corr.cod_org.notna().sum())
    log.info("Esplanada: %s de %s instituições federais ligadas a órgãos do SIAPE", ok, len(corr))


def montar_catalogo(con: duckdb.DuckDBPyConnection, baixar: bool = True) -> None:
    """Baixa (se ``baixar``) e carrega o catálogo de cursos; cria ``catalogo``, a ligação ``curso_catalogo`` (pelo nome normalizado) e a visão ``cursos_completo``. Exige ``dim_curso`` já criada."""
    import catalogo  # mesmo diretório
    if baixar:
        try:
            catalogo.atualizar(log=log.info)
            catalogo.atualizar_api(log=log.info)
        except Exception as e:  # noqa: BLE001
            log.warning("Catálogo de cursos indisponível: %s", e)
    if not catalogo.ARQ.exists():
        log.warning("Sem catálogo de cursos local; relatórios sairão sem eixo temático/avaliação.")
        return
    if not catalogo.ARQ_API.exists():   # garante o arquivo para o JOIN, mesmo vazio
        catalogo.ARQ_API.write_text("id_curso|tx_slug|media_avaliacao|total_avaliacoes|tx_idioma|tx_nome_curso\n",
                                    encoding="utf-8")
    # caminhos vêm da configuração do servidor (nunca do usuário); aspas escapadas. SQL com várias instruções
    # não aceita parâmetros, por isso o literal.
    caminho = lambda f: f.as_posix().replace("'", "''")  # noqa: E731
    con.execute(SQL_CATALOGO.format(arq=caminho(catalogo.ARQ), arq_api=caminho(catalogo.ARQ_API),
                                    norm=NORM.format('c."Nome do Curso"'), norm_d=NORM.format("d.nome_curso")))
    lig, tot, pct = con.execute("""SELECT count(c.cod_curso), count(*),
                                          sum(d.total_matriculas) FILTER (WHERE c.cod_curso IS NOT NULL) / sum(d.total_matriculas)
                                   FROM dim_curso d LEFT JOIN curso_catalogo c USING (cod_curso)""").fetchone()
    log.info("Catálogo ligado a %s de %s cursos da base (%.1f%% das matrículas).", lig, tot, 100 * pct)


def atualizar_referencias() -> None:
    """
    Atualiza catálogo, IBGE, acesso digital (INEP) e servidores por órgão (SIAPE) direto na base atual, sem
    recarregar as matrículas. A faixa digital gravada em cada matrícula só muda na próxima carga ou no --reprocessar.
    """
    if not DB.exists():
        return
    con = None
    for tentativa in range(30):
        try:
            con = duckdb.connect(str(DB))
            break
        except duckdb.Error:
            if tentativa == 0:
                log.warning("Base em uso; tentando novamente por até 5 min para atualizar o catálogo...")
            time.sleep(10)
    if con is None:
        log.warning("Não foi possível abrir a base para atualizar o catálogo.")
        return
    try:
        montar_ibge(con, baixar=False)
        montar_acesso_digital(con)
        montar_catalogo(con)
        montar_orgaos(con)
        con.execute("CHECKPOINT")
    finally:
        con.close()


def enriquecer(con: duckdb.DuckDBPyConnection, origem: str) -> None:
    """Cria ``matriculas`` a partir da tabela bruta: liga município ao IBGE (com apelidos de grafias antigas) e acrescenta as colunas analíticas; depois monta ``dim_curso``."""
    log.info("Cruzando com IBGE e montando colunas analíticas...")
    apelidos = ", ".join("('{}', '{}', '{}')".format(*(x.replace("'", "''") for x in a)) for a in APELIDOS_MUNICIPIO)
    con.execute(SQL_ENRIQUECER.format(apelidos=apelidos, origem=origem, colunas=COLUNAS_TIPADAS,
                                      norm_base=NORM.format("base.municipio_ibge")))
    sem = con.execute("""SELECT count(*) FILTER (WHERE cod_ibge IS NULL AND municipio_pessoa IS NOT NULL)
                         FROM matriculas""").fetchone()[0]
    if sem:
        log.info("  %s matrículas com município não localizado no IBGE", sem)
    con.execute(SQL_DERIVADAS)


def _conectar_build() -> duckdb.DuckDBPyConnection:
    """Abre a base em construção com limites de memória e pasta de transbordo em data/tmp."""
    return duckdb.connect(str(DB_BUILD), config={          # configuração por parâmetro, sem montar SQL
        "memory_limit": MEMORIA_DUCKDB,
        "temp_directory": (DIR_TMP / "duckdb_spill").as_posix(),
        "preserve_insertion_order": False,
    })


def _trocar_base() -> None:
    """Troca atômica (com novas tentativas caso a base esteja aberta por outro programa)."""
    for tentativa in range(30):
        try:
            os.replace(DB_BUILD, DB)
            log.info("Base atualizada: %s (%.2f GB)", DB, DB.stat().st_size / 1e9)
            return
        except PermissionError:
            if tentativa == 0:
                log.warning("Base em uso (dashboard aberto?). Tentando novamente por até 5 min...")
            time.sleep(10)
    raise RuntimeError(f"Não foi possível substituir {DB}. A base nova ficou em {DB_BUILD}.")


def carregar(csv: Path, data_arquivo: str, etag: str | None) -> None:
    """Carga completa a partir do CSV extraído: tabela bruta, verificação de linhas rejeitadas (aborta se mais de 5%), IBGE, enriquecimento, catálogo, histórico e troca atômica da base."""
    if DB_BUILD.exists():
        DB_BUILD.unlink()
    con = _conectar_build()

    # Histórico de cargas anteriores (preservado entre atualizações)
    con.execute("""CREATE TABLE historico_cargas (data_arquivo VARCHAR, etag VARCHAR, linhas BIGINT,
                   linhas_rejeitadas BIGINT, max_dt_matricula TIMESTAMP, carregado_em TIMESTAMP)""")
    con.execute("""CREATE TABLE historico_situacao (data_arquivo VARCHAR, sit_matricula VARCHAR, n BIGINT)""")
    if DB.exists():
        try:
            con.execute("ATTACH ? AS antigo (READ_ONLY)", [DB.as_posix()])
            for t in ("historico_cargas", "historico_situacao"):
                existe = con.execute("SELECT count(*) FROM duckdb_tables() WHERE database_name='antigo' AND table_name=?", [t]).fetchone()[0]
                if existe:
                    sql = f"INSERT INTO {t} SELECT * FROM antigo.{t} WHERE data_arquivo <> ?"  # nosec B608  # nomes fixos
                    con.execute(sql, [data_arquivo])
            con.execute("DETACH antigo")
        except duckdb.Error as e:
            log.warning("Não foi possível copiar o histórico da base anterior: %s", e)

    cols = "{" + ", ".join(f"'{c}': 'VARCHAR'" for c in COLUNAS) + "}"
    t0 = time.time()
    log.info("Carregando CSV no DuckDB...")
    con.execute(SQL_CARGA.format(cols=cols), [csv.as_posix()])
    linhas = con.execute("SELECT count(*) FROM matriculas_bruta").fetchone()[0]
    log.info("  %s linhas carregadas em %.0fs", f"{linhas:,}".replace(",", "."), time.time() - t0)

    # Conta linhas físicas do CSV para detectar rejeições
    with open(csv, "rb") as f:
        fisicas = sum(bloco.count(b"\n") for bloco in iter(lambda: f.read(64 * 1024 * 1024), b"")) - 1
    rejeitadas = max(0, fisicas - linhas)
    if rejeitadas:
        log.warning("  %s linhas do CSV não puderam ser lidas", rejeitadas)
    if linhas < 0.95 * fisicas:
        raise RuntimeError(f"Carga suspeita: {linhas} de {fisicas} linhas lidas. Base atual mantida.")

    montar_ibge(con)
    montar_acesso_digital(con)
    tratar_conteudistas(con, "matriculas_bruta")
    enriquecer(con, "matriculas_bruta")
    con.execute("DROP TABLE matriculas_bruta")
    montar_catalogo(con)
    montar_orgaos(con)
    con.execute("""INSERT INTO historico_cargas
                   SELECT ?, ?, ?, ?, (SELECT max(dt_matricula) FROM matriculas), now()""",
                [data_arquivo, etag, linhas, rejeitadas])
    con.execute("""INSERT INTO historico_situacao
                   SELECT ?, situacao, count(*) FROM matriculas GROUP BY 2""", [data_arquivo])
    con.execute("CHECKPOINT")
    con.close()
    _trocar_base()


def reprocessar() -> None:
    """Refaz IBGE + colunas analíticas + derivadas a partir da base atual (sem baixar nada)."""
    if not DB.exists():
        raise RuntimeError("Não há base para reprocessar. Rode a atualização normal primeiro.")
    if DB_BUILD.exists():
        DB_BUILD.unlink()
    log.info("Reprocessando a base atual...")
    con = _conectar_build()
    con.execute("ATTACH ? AS antigo (READ_ONLY)", [DB.as_posix()])
    for t in ("historico_cargas", "historico_situacao"):
        con.execute(f"CREATE TABLE {t} AS SELECT * FROM antigo.{t}")  # nosec B608  # nomes fixos do código
    # parte do nome ORIGINAL do conteudista (se a base já foi tratada), para a padronização valer de novo
    tem_original = con.execute("""SELECT count(*) FROM duckdb_columns() WHERE database_name = 'antigo'
                                  AND table_name = 'matriculas' AND column_name = 'conteudista_original'""").fetchone()[0]
    colunas = COLUNAS_TIPADAS.replace(
        "conteudista,", "coalesce(conteudista_original, conteudista) AS conteudista,") if tem_original else COLUNAS_TIPADAS
    con.execute(f"CREATE TABLE matriculas_bruta AS SELECT {colunas} FROM antigo.matriculas")  # nosec B608  # colunas fixas
    con.execute("DETACH antigo")
    montar_ibge(con)
    montar_acesso_digital(con)
    tratar_conteudistas(con, "matriculas_bruta")
    enriquecer(con, "matriculas_bruta")
    con.execute("DROP TABLE matriculas_bruta")
    montar_catalogo(con)
    montar_orgaos(con)
    con.execute("CHECKPOINT")
    con.close()
    _trocar_base()


def limpar_downloads_antigos() -> None:
    """Mantém só os MANTER_DOWNLOADS arquivos mais recentes e remove downloads parciais com mais de 3 dias."""
    arquivos = sorted(DIR_DOWNLOAD.glob("*_escolavirtual_dadosabertos_matriculas_utf8.rar"))
    for a in arquivos[:-MANTER_DOWNLOADS]:
        log.info("Removendo download antigo: %s", a.name)
        a.unlink()
    for p in DIR_DOWNLOAD.glob("*.part"):
        if time.time() - p.stat().st_mtime > 3 * 86400:
            p.unlink()


# ----------------------------------------------------------------------------- principal
def main() -> int:
    """Ponto de entrada da linha de comando. Devolve 0 em sucesso e 1 em falha (código registrado pelo agendador)."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--forcar", action="store_true", help="recarrega mesmo sem mudança no arquivo")
    ap.add_argument("--arquivo", type=Path, help="usa um arquivo .rar/.zip já baixado")
    ap.add_argument("--referencias", action="store_true",
                    help="atualiza só catálogo de cursos e tabelas do IBGE na base atual (rápido)")
    ap.add_argument("--reprocessar", action="store_true",
                    help="refaz o cruzamento com o IBGE e as tabelas derivadas a partir da base atual")
    ap.add_argument("--origem", choices=["manual", "agendador", "painel"], default="manual",
                    help="quem pediu a carga (só para o registro)")
    args = ap.parse_args()

    configurar_log()
    for d in (DIR_DOWNLOAD, DIR_TMP):
        d.mkdir(parents=True, exist_ok=True)
    try:
        with Trava(ARQ_TRAVA, args.origem):
            log.info("Carga iniciada (origem: %s).", args.origem)
            return _executar(args)
    except CargaEmAndamento:
        log.warning("Outra carga já está em andamento; esta não foi executada.")
        return 2


def _executar(args: argparse.Namespace) -> int:
    estado = ler_estado()
    try:
        if args.referencias:
            atualizar_referencias()
            log.info("Referências atualizadas.")
            return 0
        if args.reprocessar:
            reprocessar()
            log.info("Reprocessamento concluído.")
            return 0
        if args.arquivo:
            arquivo = args.arquivo.resolve()
            m = re.match(r"(\d{8})", arquivo.name)
            data, etag = (m.group(1) if m else dt.date.today().strftime("%Y%m%d")), None
        else:
            data, url, cab = localizar_arquivo_mais_recente()
            etag = cab.get("etag", "").strip('"') or None
            if not args.forcar and etag and estado.get("etag") == etag and DB.exists():
                log.info("Arquivo %s já carregado (mesmo ETag). Atualizando só o catálogo de cursos.", data)
                atualizar_referencias()
                estado["verificado_em"] = dt.datetime.now().isoformat(timespec="seconds")
                salvar_estado(estado)
                return 0
            arquivo = DIR_DOWNLOAD / PADRAO_NOME.format(data=data)
            baixar(url, arquivo, int(cab["content-length"]))

        csv = extrair_csv(arquivo)
        try:
            carregar(csv, data, etag)
        finally:
            csv.unlink(missing_ok=True)
            shutil.rmtree(DIR_TMP / "duckdb_spill", ignore_errors=True)

        agora = dt.datetime.now().isoformat(timespec="seconds")
        estado.update({"data_arquivo": data, "etag": etag, "atualizado_em": agora, "verificado_em": agora})
        salvar_estado(estado)
        limpar_downloads_antigos()
        log.info("Atualização concluída com sucesso.")
        return 0
    except Exception:
        log.exception("Falha na atualização")
        return 1


if __name__ == "__main__":
    sys.exit(main())
