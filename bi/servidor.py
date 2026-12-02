"""
Entrada do painel no contêiner: ``streamlit run bi/servidor.py``.

É o mesmo painel de ``bi/app.py``, servido como aplicação ASGI (``st.App``) com:

- a proteção HTTP de ``bi/protecao_http.py`` (cabeçalhos de segurança, limites por IP, senha opcional), que
  dispensa um proxy reverso à parte;
- o agendador da carga diária (``bi/agendador.py``) numa linha de execução, quando ``BI_EVG_AGENDAR=1``. A carga
  roda em processo filho, então a memória dela volta ao sistema ao fim.

Assim tudo cabe em **um contêiner e um processo**. No uso local (Windows) continue com ``streamlit run bi/app.py``.
"""
import os
from contextlib import asynccontextmanager

import streamlit as st
from starlette.middleware import Middleware
from streamlit import net_util

import agendador
import protecao_http

# O Streamlit consulta um serviço da AWS (checkip.amazonaws.com) para descobrir o IP público do servidor, só para
# exibi-lo no log e como último recurso na checagem de origem do WebSocket. O painel não deve falar com terceiros:
# a consulta é desligada aqui (o endereço de acesso vem de STREAMLIT_BROWSER_SERVER_ADDRESS).
net_util.get_external_ip = lambda: None


@asynccontextmanager
async def ciclo_de_vida(app):
    if os.environ.get("BI_EVG_AGENDAR") == "1":
        agendador.iniciar_em_segundo_plano()
    yield


app = st.App("app.py", middleware=[Middleware(protecao_http.configurada)], lifespan=ciclo_de_vida)
