"""
Servidores do Poder Executivo Federal por órgão (SIAPE, Portal da Transparência), denominador da **adesão** na
página Esplanada, e a correspondência entre a instituição informada pelo aluno na EVG e o órgão do SIAPE.

- Download: ``{AAAAMM}_Servidores_SIAPE.zip`` do mês mais recente publicado. Do arquivo ``Cadastro`` só se guarda a
  **contagem** de servidores distintos por órgão de exercício (nenhum dado pessoal fica em disco); renovado a cada
  30 dias. Ficam de fora residentes, Mais Médicos, vínculos temporários, estatais e órgãos militares (na EVG seus
  empregados vêm sem o poder informado) e os servidores em exercício fora do Executivo Federal (estados,
  municípios, Judiciário, Legislativo, MP) ou em ex-territórios.
- Polícia Federal, PRF, Banco Central e estatais não estão no SIAPE publicado: aparecem sem adesão.
- Correspondência (:func:`casar_orgaos`): nomes normalizados (sem acentos, preposições e "Fundação"; "Instituto
  Federal de Educação, Ciência e Tecnologia de X" = "Instituto Federal de X"), palavras comparadas pelo começo
  (abreviações como "MIN DESENV" casam com "Ministério do Desenvolvimento"). Casos especiais no arquivo versionado
  ``tabelas/orgaos_correspondencia.csv``.

Uso: ``python bi/siape.py [--forcar]``.
"""
from __future__ import annotations

import datetime as dt
import re
import shutil
import sys
import time
import unicodedata
import zipfile
from pathlib import Path

import duckdb
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rede  # noqa: E402
from config import DADOS, TABELAS, offline  # noqa: E402

DIR = DADOS / "siape"
ARQ = DIR / "servidores_por_orgao.csv"
ARQ_ALIASES = TABELAS / "orgaos_correspondencia.csv"
URL = "https://portaldatransparencia.gov.br/download-de-dados/servidores/{aaaamm}_Servidores_SIAPE"
VALIDADE_DIAS = 30
#: Tetos de tamanho (o ZIP real tem ~100 MB e o cadastro ~1 GB).
LIMITE_ZIP, LIMITE_CSV = 2 * 1024**3, 6 * 1024**3

#: Exercício fora do Executivo Federal (servidores cedidos) ou em ex-territórios: não entram no denominador.
FORA = r"^(?:Estados|Prefeitura|Governo do|Tribunal|C[aâ]mara|Senado|Minist[eé]rio P[uú]blico|Superior Tribunal|" \
       r"Supremo|Conselho Nacional de Justi|Defensoria P[uú]blica do Estado|Assembl)"
#: Estatais e órgãos militares: no cadastro da EVG seus empregados e servidores vêm sem o poder informado (não
#: entram no numerador), então também saem do denominador.
FORA_ESCOPO = (r"^(?:Companhia|Empresa|Amaz[oô]nia Azul|Comando d[aoe] |Caixa de |Hospital |Nuclebr|Servi[cç]o Federal de "
               r"Processamento|Funda[cç][aã]o Habitacional|Poder Executivo Federal$|Defensoria P[uú]blica)"
               r"|\bS\s?[./]\s?A\b")

#: Situações fora do denominador: residentes/Mais Médicos e vínculos temporários (censo, professores substitutos).
SITUACOES_FORA = ("RESIDENCIA E PMM", "Sigiloso", "CONTRATO TEMPORARIO", "CONT.PROF.SUBSTITUTO", "CONTR.TEMPORARIO CLT",
                  "CONTR.PROF.VISITANTE", "CONT.PROF.TEMPORARIO", "MILITARES TEMPORARIO", "CDT AGU EMERGENCIAL",
                  "TABELISTA(ESP/EMERG)", "CDT PROF/TUT.MMEDICO")

SQL_AGREGAR = """
SELECT COD_ORG_EXERCICIO AS cod_org, any_value(ORG_EXERCICIO) AS orgao,
       any_value(ORGSUP_EXERCICIO) AS orgao_superior, count(DISTINCT Id_SERVIDOR_PORTAL) AS servidores
FROM read_csv('{arq}', delim=';', header=true, encoding='latin-1', all_varchar=true, strict_mode=false)
WHERE COD_ORG_EXERCICIO NOT IN ('-1', '') AND SITUACAO_VINCULO NOT IN ({fora})
GROUP BY 1
"""


# ---------------------------------------------------------------------------------- funções puras
_STOP = {"de", "da", "do", "das", "dos", "e", "em", "a", "o", "fundacao", "func"}


def normalizar(nome: str) -> list[str]:
    """Palavras significativas de um nome de órgão (sem acentos, caixa, pontuação, sufixo de UF e preposições)."""
    s = unicodedata.normalize("NFKD", str(nome)).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\s+-\s+[a-z]{2}\s*$", "", s)
    s = " ".join(re.sub(r"[^a-z0-9 ]", " ", s).split())
    s = re.sub(r"\binstituto federal (?:de )?educacao ciencia e tecnologia\b", "instituto federal", s)
    return [w for w in s.split() if w not in _STOP]


def _casa(a: str, b: str) -> bool:
    k = min(len(a), len(b), 6)
    return k >= 3 and a[:k] == b[:k] if not (a.isdigit() or b.isdigit()) else a == b


def semelhanca(a: list[str], b: list[str]) -> float:
    """Palavras de ``a`` com par em ``b`` (cada uma usada uma vez) ÷ tamanho da maior lista."""
    if not a or not b:
        return 0.0
    livres = list(b)
    pares = 0
    for w in a:
        j = next((i for i, x in enumerate(livres) if _casa(w, x)), None)
        if j is not None:
            pares += 1
            livres.pop(j)
    return pares / max(len(a), len(b))


def ler_aliases(arquivo: Path | None = None) -> dict[str, str]:
    """``tabelas/orgaos_correspondencia.csv``: ``instituicao;orgao_siape`` (nome do órgão como no SIAPE ou código)."""
    arquivo = arquivo or ARQ_ALIASES
    if not arquivo.exists():
        return {}
    out = {}
    for i, linha in enumerate(arquivo.read_text(encoding="utf-8-sig").splitlines()):
        partes = [p.strip() for p in linha.split(";")]
        if i == 0 and partes[0].lower() == "instituicao" or not linha.strip() or linha.startswith("#"):
            continue
        if len(partes) >= 2 and partes[0] and partes[1]:
            out[partes[0]] = partes[1]
    return out


def no_escopo(orgaos: pd.DataFrame) -> pd.DataFrame:
    """Tira estatais e órgãos militares (ver :data:`FORA_ESCOPO`) e quem está em exercício fora do Executivo Federal."""
    nomes = orgaos.orgao.fillna("")
    fora = nomes.str.contains(FORA_ESCOPO, regex=True, case=False) | nomes.str.contains(FORA, regex=True)
    return orgaos[~fora].reset_index(drop=True)


def consolidar(orgaos: pd.DataFrame) -> pd.DataFrame:
    """
    Junta órgãos com o mesmo nome normalizado (o SIAPE mantém códigos antigos e novos do mesmo órgão, ex.:
    "MINISTERIO DA DEFESA" e "Ministério da Defesa"): soma os servidores e fica com o código, o nome e o órgão
    superior do registro maior. Função pura, testada.
    """
    if orgaos.empty:
        return orgaos
    d = orgaos.assign(_k=orgaos.orgao.map(lambda o: " ".join(normalizar(o)))).sort_values("servidores", ascending=False)
    soma = d.groupby("_k").servidores.sum()
    out = d.drop_duplicates("_k").copy()
    out["servidores"] = out._k.map(soma)
    return out.drop(columns="_k").sort_values("servidores", ascending=False).reset_index(drop=True)


def casar_orgaos(instituicoes: list[str], orgaos: pd.DataFrame, aliases: dict[str, str] | None = None,
                 limiar: float = 0.75) -> pd.DataFrame:
    """
    Correspondência instituição (EVG) → órgão (SIAPE). ``orgaos`` tem ``cod_org`` e ``orgao`` (de preferência já
    :func:`consolidar`). Ordem: alias manual (chave e destino comparados sem acentos e caixa; destino pode ser o
    código; ``-`` = sem correspondência), nome normalizado idêntico, maior semelhança ≥ ``limiar`` e sem empate
    próximo (diferença ≥ 0,1 para o 2º). Devolve ``instituicao``, ``cod_org`` e ``metodo``.
    """
    def chave(s: str) -> str:
        return " ".join(normalizar(s))
    aliases = {chave(k): v for k, v in (aliases or {}).items()}
    norm = [(r.cod_org, r.orgao, normalizar(r.orgao)) for r in orgaos.itertuples()]
    por_nome: dict[str, str] = {}
    for c, _, tt in norm:                       # nomes repetidos: fica o primeiro (o maior, se consolidado)
        por_nome.setdefault(" ".join(tt), c)
    codigos = {str(c) for c, _, _ in norm}
    linhas = []
    for inst in instituicoes:
        if not isinstance(inst, str) or not inst.strip():
            continue
        t = normalizar(inst)
        if " ".join(t) in aliases:
            alvo = aliases[" ".join(t)]
            cod = alvo if alvo in codigos else por_nome.get(chave(alvo))
            linhas.append({"instituicao": inst, "cod_org": cod, "metodo": "manual"})
            continue
        if " ".join(t) in por_nome:
            linhas.append({"instituicao": inst, "cod_org": por_nome[" ".join(t)], "metodo": "nome"})
            continue
        notas = sorted(((semelhanca(t, tt), c) for c, _, tt in norm), key=lambda x: x[0], reverse=True)
        if notas and notas[0][0] >= limiar and (len(notas) == 1 or notas[0][0] - notas[1][0] >= 0.1):
            linhas.append({"instituicao": inst, "cod_org": notas[0][1], "metodo": "semelhanca"})
        else:
            linhas.append({"instituicao": inst, "cod_org": None, "metodo": "sem correspondência"})
    return pd.DataFrame(linhas, columns=["instituicao", "cod_org", "metodo"])


def tipo_orgao(nome: str) -> str:
    """Natureza do órgão, pelo nome: administração direta, ensino federal, agência reguladora ou autarquia/fundação."""
    t = " ".join(normalizar(nome))
    if re.search(r"\b(universidade|univ|univer|instituto federal|centro federal educacao|colegio pedro)\b", t):
        return "Universidades e institutos federais"
    if re.match(r"(ministerio|min |presidencia|casa civil|advocacia geral|controladoria geral|vice presidencia|"
                r"gabinete seguranca)", t):
        return "Ministérios e órgãos da Presidência"
    if t.startswith("agencia nacional") or "agencia nacional" in t:
        return "Agências reguladoras"
    return "Autarquias e fundações"


# ---------------------------------------------------------------------------------- download
def agregar(arq_csv: Path) -> pd.DataFrame:
    fora = ", ".join("'" + s + "'" for s in SITUACOES_FORA)
    with duckdb.connect() as con:
        df = con.execute(SQL_AGREGAR.format(arq=arq_csv.as_posix().replace("'", "''"), fora=fora)).df()
    return no_escopo(df)


def atualizar(forcar: bool = False, log=print) -> bool:
    """Baixa o SIAPE do mês mais recente publicado e grava a contagem por órgão. ``True`` se atualizou."""
    DIR.mkdir(parents=True, exist_ok=True)
    if offline():
        return False
    if not forcar and ARQ.exists() and time.time() - ARQ.stat().st_mtime < VALIDADE_DIAS * 86400:
        return False
    tmp = DIR / "tmp"
    shutil.rmtree(tmp, ignore_errors=True)   # sobra de execução interrompida: pode conter dados pessoais brutos
    tmp.mkdir()
    try:
        mes = dt.date.today().replace(day=1)
        for _ in range(8):
            mes = (mes - dt.timedelta(days=1)).replace(day=1)
            aaaamm = f"{mes:%Y%m}"
            zip_ = tmp / f"{aaaamm}.zip"
            try:
                rede.baixar(URL.format(aaaamm=aaaamm), zip_, limite=LIMITE_ZIP, timeout=600)
            except Exception as e:  # noqa: BLE001 - mês ainda não publicado (404) ou falha de rede: tenta o anterior
                log(f"SIAPE: {mes:%m/%Y} indisponível ({type(e).__name__})")
                continue
            if not zipfile.is_zipfile(zip_):
                log(f"SIAPE: {mes:%m/%Y} não é um ZIP válido")
                continue
            log(f"SIAPE: cadastro de {mes:%m/%Y}...")
            with zipfile.ZipFile(zip_) as z:
                nome = next(n for n in z.namelist() if n.endswith("_Cadastro.csv"))
            csv = tmp / "cadastro.csv"
            rede.extrair_membro(zip_, nome, csv, LIMITE_CSV)
            df = agregar(csv).assign(referencia=f"{mes:%Y-%m}")
            if df.servidores.sum() < 100_000:
                raise RuntimeError(f"SIAPE {aaaamm}: só {df.servidores.sum()} servidores")
            df.to_csv(ARQ, index=False)
            log(f"SIAPE: {df.servidores.sum():,} servidores em {len(df)} órgãos ({mes:%m/%Y}).".replace(",", "."))
            return True
        raise RuntimeError("nenhum arquivo do SIAPE encontrado nos últimos 8 meses")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    atualizar(forcar="--forcar" in sys.argv)
