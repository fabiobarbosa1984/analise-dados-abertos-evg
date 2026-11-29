"""
Consulta SQL: consultas livres (somente leitura) na base DuckDB, com exemplos e exportação em CSV.
A conexão é aberta em modo read_only, então nenhuma consulta altera a base.
"""
import streamlit as st

import nucleo as nc

EXEMPLOS = {
    "Matrículas por ano e região": """SELECT ano, regiao, count(*) AS matriculas
FROM matriculas
GROUP BY ALL ORDER BY ano, regiao""",
    "Cursos com maior taxa de conclusão (mín. 1.000 encerradas)": """SELECT nome_curso, count(*) AS encerradas,
       round(avg(concluiu::INT) * 100, 1) AS pct_conclusao
FROM matriculas
WHERE situacao <> 'Em andamento'
GROUP BY nome_curso HAVING count(*) >= 1000
ORDER BY pct_conclusao DESC LIMIT 30""",
    "Alunos por 100 mil habitantes, por município (MA)": """SELECT i.municipio, i.populacao,
       count(DISTINCT m.codigo_pessoa) AS alunos,
       round(count(DISTINCT m.codigo_pessoa) / i.populacao * 1e5) AS por_100k
FROM ibge_municipio i
LEFT JOIN matriculas m ON m.cod_ibge = i.cod_ibge AND m.ano = 2026
WHERE i.uf = 'MA'
GROUP BY ALL ORDER BY por_100k""",
    "Temáticas por esfera dos servidores": """SELECT tematica, esfera, count(*) AS n
FROM matriculas WHERE vinculo = 'Servidor público'
GROUP BY ALL ORDER BY n DESC LIMIT 50""",
    "Matrículas por hora do dia": """SELECT hora, count(*) AS n FROM matriculas GROUP BY 1 ORDER BY 1""",
}

st.markdown("Consultas livres em SQL (DuckDB), **somente leitura**. Tabelas: `matriculas` (uma linha por "
            "matrícula), `dim_curso`, `ibge_municipio`, `ibge_uf`, `ibge_raca_uf`, `historico_cargas`, "
            "`historico_situacao`. Os filtros da barra lateral **não** se aplicam aqui.")


def usar_exemplo():
    st.session_state["sql_texto"] = EXEMPLOS[st.session_state["sql_exemplo"]]


st.selectbox("Exemplos", list(EXEMPLOS), index=None, placeholder="Escolha um exemplo para começar", key="sql_exemplo",
             on_change=usar_exemplo)
if "sql_texto" not in st.session_state:
    st.session_state["sql_texto"] = next(iter(EXEMPLOS.values()))
sql = st.text_area("SQL", key="sql_texto", height=200)
if st.button("Executar", type="primary", icon=":material/play_arrow:", key="sql_executar"):
    try:
        df = nc.q(sql)
        st.caption(f"{nc.n(len(df))} linhas")
        st.dataframe(df, hide_index=True, key="sql_resultado", alt="Resultado da consulta")
        st.download_button("Baixar CSV", df.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
                           "consulta.csv", icon=":material/download:", key="sql_baixar")
    except Exception as e:  # noqa: BLE001
        st.error(str(e), icon=":material/error:")

with st.expander("Colunas de `matriculas`"):
    st.dataframe(nc.q("DESCRIBE matriculas")[["column_name", "column_type"]], hide_index=True, key="sql_colunas",
                 alt="Colunas da tabela matriculas")
