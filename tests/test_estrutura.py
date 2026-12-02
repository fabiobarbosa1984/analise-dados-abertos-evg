"""
Organização do repositório: os caminhos que o código, o contêiner e os atalhos usam existem de fato.
Protege reorganizações de pastas (um arquivo movido sem atualizar quem o usa quebra aqui, não em produção).
"""
from __future__ import annotations

import re

import config
from conftest import RAIZ

#: O que pode ficar na raiz (o resto vai para pastas). Arquivos ocultos e pastas locais não contam.
RAIZ_PERMITIDA = {"README.md", "LICENSE", "pyproject.toml", "requirements.txt", "requirements-dev.txt",
                  "compose.yaml"}


def test_raiz_enxuta():
    soltos = {p.name for p in RAIZ.iterdir() if p.is_file() and not p.name.startswith(".")}
    assert soltos <= RAIZ_PERMITIDA, f"arquivos novos na raiz: {sorted(soltos - RAIZ_PERMITIDA)}"


def test_tabelas_versionadas_existem():
    assert config.ARQ_PADRONIZACAO.is_file()
    assert (config.TABELAS / "orgaos_correspondencia.csv").is_file()
    assert (config.TABELAS / "campanhas.exemplo.csv").is_file()
    import siape
    assert siape.ARQ_ALIASES.is_file()


def test_campanhas_ficam_em_config_por_padrao(monkeypatch):
    import importlib
    monkeypatch.delenv("BI_EVG_CAMPANHAS", raising=False)
    novo = importlib.reload(config)
    try:
        assert novo.ARQ_CAMPANHAS == (RAIZ / "config" / "campanhas.csv").resolve()
    finally:
        monkeypatch.undo()
        importlib.reload(config)


def test_dockerfile_copia_o_que_existe():
    dockerfile = (RAIZ / "docker" / "Dockerfile").read_text(encoding="utf-8")
    for linha in dockerfile.splitlines():
        if linha.startswith("COPY ") and "--from=" not in linha:
            *origens, _destino = linha.split()[1:]
            for origem in origens:
                assert (RAIZ / origem).exists(), f"COPY de caminho inexistente: {origem}"
    compose = (RAIZ / "compose.yaml").read_text(encoding="utf-8")
    caminho = re.search(r"dockerfile:\s*(\S+)", compose).group(1)
    assert (RAIZ / caminho).is_file()
    assert (RAIZ / (caminho + ".dockerignore")).is_file(), "o .dockerignore deve ficar ao lado do Dockerfile"
    ignorar = (RAIZ / (caminho + ".dockerignore")).read_text(encoding="utf-8").splitlines()
    for item in ignorar:
        if item.startswith("!"):
            assert (RAIZ / item[1:].rstrip("/")).exists(), f"dockerignore libera caminho inexistente: {item}"


def test_atalhos_apontam_para_arquivos_existentes():
    for bat in (RAIZ / "scripts" / "windows").glob("*.bat"):
        texto = bat.read_text(encoding="utf-8")
        assert 'cd /d "%~dp0..\\.."' in texto, bat.name
        for alvo in re.findall(r"bi\\[\w\\]+\.py", texto):
            assert (RAIZ / alvo.replace("\\", "/")).is_file(), (bat.name, alvo)
    for sh in (RAIZ / "scripts" / "linux").glob("*.sh"):
        texto = sh.read_text(encoding="utf-8")
        assert 'cd "$(dirname "$0")/../.."' in texto, sh.name
        for alvo in re.findall(r"bi/[\w/]+\.py", texto):
            assert (RAIZ / alvo).is_file(), (sh.name, alvo)


def test_links_da_documentacao_existem():
    """Links relativos em Markdown ([texto](caminho)) apontam para arquivos que existem."""
    arquivos = [RAIZ / "README.md", *RAIZ.glob("docs/*.md"), *RAIZ.glob(".github/*.md"), RAIZ / ".claude" / "CLAUDE.md"]
    quebrados = []
    for md in arquivos:
        for alvo in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", md.read_text(encoding="utf-8")):
            if alvo.startswith(("http://", "https://", "mailto:")):
                continue
            if not (md.parent / alvo).exists():
                quebrados.append(f"{md.relative_to(RAIZ)} → {alvo}")
    assert not quebrados, quebrados
