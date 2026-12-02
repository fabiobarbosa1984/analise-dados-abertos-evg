"""Verificação de saúde do contêiner (HEALTHCHECK do Dockerfile): 0 se o painel responde, 1 se não.

Usa HTTPS quando o certificado do Streamlit está configurado. O certificado não é conferido aqui porque a
chamada é para o próprio contêiner (127.0.0.1), onde o nome do certificado nunca confere.
"""
import os
import ssl
import sys
import urllib.request

ESQUEMA = "https" if os.environ.get("STREAMLIT_SERVER_SSL_CERT_FILE") else "http"
PORTA = os.environ.get("STREAMLIT_SERVER_PORT", "8501")
URL = f"{ESQUEMA}://127.0.0.1:{PORTA}/_stcore/health"

if __name__ == "__main__":
    contexto = ssl._create_unverified_context() if ESQUEMA == "https" else None  # nosec B323  # só 127.0.0.1
    try:
        with urllib.request.urlopen(URL, timeout=4, context=contexto) as r:  # nosec B310  # URL fixa local
            sys.exit(0 if r.status == 200 else 1)
    except OSError:
        sys.exit(1)
