"""BI local · Matrículas da Escola Virtual.Gov.   Execute:  streamlit run bi/app.py"""
import streamlit as st

import nucleo as nc

# ícone local: o favicon ":material/..." seria baixado do fonts.gstatic.com (requisição externa, barrada pela CSP)
st.set_page_config(page_title="BI · Escola Virtual.Gov", page_icon=str(nc.ASSETS / "favicon.png"), layout="wide")

# A barra lateral é teal escuro nos dois modos: usa o logo branco
st.logo(str(nc.ASSETS / "logo-white.svg"), size="large", link="https://www.escolavirtual.gov.br")

if not nc.DB.exists():
    st.error("Base não encontrada. No contêiner, a primeira carga começa sozinha e leva de 15 a 25 minutos; fora dele, rode `python bi/atualizar.py`.", icon=":material/error:")
    st.stop()

paginas = {
    "": [
        st.Page("app_pages/sumario.py", title="Sumário executivo", icon=":material/summarize:", default=True,
                help="Uma página para a direção: resultados, comparações, destaques, território, gênero e raça."),
        st.Page("app_pages/visao_geral.py", title="Visão geral", icon=":material/dashboard:",
                help="Indicadores principais do período, evolução das matrículas e comparação com o ano anterior."),
        st.Page("app_pages/destaques.py", title="Tendências e destaques", icon=":material/trending_up:",
                help="Cursos e temáticas com procura acima ou abaixo da média histórica, novos cursos e alertas."),
        st.Page("app_pages/cursos.py", title="Ranking de cursos", icon=":material/leaderboard:",
                help="Ranking completo de cursos com variação, posição, conclusão e perfil."),
        st.Page("app_pages/curso.py", title="Análise de curso", icon=":material/query_stats:",
                help="Tudo sobre um curso: lançamento, evolução, picos e vales de procura, público e trajetória dos alunos."),
        st.Page("app_pages/conteudistas.py", title="Parceiros Conteudistas", icon=":material/handshake:",
                help="Parceiros que produzem os cursos: volume, crescimento (YoY/MoM), perfil do público e penetração."),
        st.Page("app_pages/esplanada.py", title="Esplanada", icon=":material/account_balance:",
                help="Servidores do Executivo Federal: adesão por órgão (SIAPE), cursos e temas mais e menos procurados."),
        st.Page("app_pages/publico.py", title="Perfil do público", icon=":material/groups:",
                help="Demografia dos alunos, comparação com o Censo 2022, conclusão por grupo e fidelização."),
        st.Page("app_pages/geografia.py", title="Geografia e alcance", icon=":material/map:",
                help="Mapas por UF e município, matrículas por habitante e alcance em regiões menos desenvolvidas."),
        st.Page("app_pages/atencao.py", title="Pontos de atenção", icon=":material/report:",
                help="Problemas de qualidade da base e oportunidades de melhoria detectados automaticamente."),
        st.Page("app_pages/campanhas.py", title="Efeito de campanhas", icon=":material/campaign:",
                help="Mede se uma campanha aumentou as inscrições, comparando com o esperado e com janelas comuns."),
    ],
    "Ferramentas": [
        st.Page("app_pages/consulta.py", title="Consulta SQL", icon=":material/terminal:",
                help="Consultas livres, somente leitura, sobre a base local; exporta o resultado em CSV."),
        st.Page("app_pages/sobre.py", title="Sobre os dados", icon=":material/info:",
                help="Origem dos dados, histórico de cargas, dicionário de colunas e notas metodológicas."),
    ],
}
pagina = st.navigation(paginas, position="sidebar")

# Filtros globais (valem para todas as páginas de análise)
st.session_state["_filtros"] = nc.barra_filtros()

st.title(pagina.title)
pagina.run()
