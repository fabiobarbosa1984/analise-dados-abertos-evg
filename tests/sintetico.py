"""
Gerador de dados sintéticos para os testes.

Produz, numa pasta vazia, tudo o que o BI precisa para funcionar **sem internet**:

- ``AAAAMMDD_escolavirtual_dadosabertos_matriculas_utf8.rar``: um ZIP (como o arquivo real) com o CSV de
  matrículas no layout oficial (28 colunas, separador ``|``);
- ``ibge/``: municípios com população e PIB, cor/raça do Censo e malhas GeoJSON (quadrados simples);
- ``catalogo/``: catálogo de cursos (CSV oficial) e o complemento da API (slug, avaliação);
- ``inep/``: acesso digital das escolas públicas por município (já agregado, como o produzido por ``inep.py``);
- ``siape/``: servidores do Executivo Federal por órgão (já agregado, como o produzido por ``siape.py``).

Os dados incluem, de propósito, os casos difíceis encontrados na base real:
linha malformada, município com grafia antiga (``Açu``), município inexistente, município vazio,
idade inválida, status ``Não Concluído``, curso fora do catálogo, curso com pontuação diferente do
catálogo e matrículas do dia corrente (dia parcial, gerado de madrugada).

:func:`gerar` devolve a "verdade" (contagens esperadas) para os testes compararem com o resultado do pipeline.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import random
import zipfile
from pathlib import Path

COLUNAS = [
    "cod_matricula", "dt_matricula", "cod_curso", "nome_curso", "cod_turma", "nome_turma",
    "modalidade_turma", "carga_horaria", "dt_inicio_insc", "dt_fim_insc", "dt_inicio", "dt_fim",
    "conteudista", "tematica", "sit_matricula", "codigo_pessoa", "sexo", "idade", "deficiencia",
    "raca", "nacionalidade", "uf_pessoa", "municipio_pessoa", "instituicao", "poder", "esfera",
    "uf_servidor", "municipio_servidor",
]

DATA_ARQUIVO = dt.date(2026, 11, 28)
ULTIMO_DIA_COMPLETO = DATA_ARQUIVO - dt.timedelta(days=1)
INICIO = dt.date(2024, 11, 1)

# (cod_ibge, nome IBGE, uf, uf_nome, região, capital?, população, PIB mil R$)
MUNICIPIOS = [
    (5300108, "Brasília", "DF", "Distrito Federal", "Centro-Oeste", True, 3_000_000, 365_000_000),
    (3550308, "São Paulo", "SP", "São Paulo", "Sudeste", True, 11_900_000, 900_000_000),
    (3509502, "Campinas", "SP", "São Paulo", "Sudeste", False, 1_150_000, 80_000_000),
    (2408102, "Natal", "RN", "Rio Grande do Norte", "Nordeste", True, 750_000, 20_000_000),
    (2400208, "Assú", "RN", "Rio Grande do Norte", "Nordeste", False, 58_000, 900_000),
    (2111300, "São Luís", "MA", "Maranhão", "Nordeste", True, 1_040_000, 30_000_000),
    (2104552, "Ribeirãozinho do Maranhão", "MA", "Maranhão", "Nordeste", False, 6_000, 60_000),
    (1400100, "Boa Vista", "RR", "Roraima", "Norte", True, 440_000, 12_000_000),
    (1400605, "São Luiz do Anauá", "RR", "Roraima", "Norte", False, 8_000, 150_000),
    (2704302, "Maceió", "AL", "Alagoas", "Nordeste", True, 960_000, 25_000_000),
]
# Órgãos do SIAPE (código, nome no SIAPE, órgão superior, servidores) e instituições como o aluno informa na EVG.
# "Polícia Federal" não está no SIAPE publicado (fica sem adesão), como na base real.
ORGAOS_SIAPE = [
    ("36000", "Ministério da Saúde", "Sem informação", 5000),
    ("57202", "Instituto Nacional do Seguro Social", "MINISTERIO DA PREVIDENCIA SOCIAL", 3000),
    ("26999", "Universidade Federal de Teste", "Ministério da Educação", 2000),
    ("46000", "MIN GESTAO E INOV EM SERV PUBLICOS", "Sem informação", 1500),
]
INSTITUICOES = ["Ministério da Saúde", "Instituto Nacional do Seguro Social", "Universidade Federal de Teste",
                "Ministério da Gestão e da Inovação em Serviços Públicos", "Polícia Federal"]
FAIXAS_DIGITAL = ["1. Muito baixo", "2. Baixo", "3. Médio", "4. Alto", "5. Muito alto"]

REGIAO_SIGLA = {"Norte": "N", "Nordeste": "NE", "Sudeste": "SE", "Sul": "S", "Centro-Oeste": "CO"}

# Como o município aparece na base de matrículas (inclui grafias antigas e casos sem correspondência)
GRAFIA_MATRICULA = {
    2400208: "Açu",                         # grafia antiga -> apelido no pipeline
    1400605: "São Luiz",                    # grafia antiga -> apelido no pipeline
    2104552: "Governador Edison Lobão",     # nome antigo -> apelido no pipeline
}

# (código anonimizado, nome na base de matrículas, temática, conteudista, carga horária, peso de sorteio)
CURSOS = [
    ("c0etica0001", "Ética e Serviço Público", "Ética e Integridade", "Enap", "20", 5),
    ("c0riscos002", "Gestão de Riscos – Básico!", "Gestão de Riscos", "CGU", "30", 3),
    ("c0libras003", "Introdução à Libras", "Diversidade e Inclusão", "Enap", "40", 3),
    ("c0exclus004", "Programa Exclusivo de Formação Inicial", "Formação Inicial", "Enap", "60", 1),
]
# Catálogo oficial: o curso "exclusivo" não está nele; "Gestão de Riscos" aparece com pontuação diferente.
CATALOGO = [
    (4, "Ética e Serviço Público", "Gestão Pública", "Ética e Integridade pública", "20", "30", "01/03/21",
     "etica-e-servico-publico", "4.9", "120"),
    (77, "Gestão de Riscos - Básico", "Gestão Pública / Transparência e Controle", "", "30", "60", "15/06/25",
     "gestao-de-riscos-basico", "4.6", "45"),
    (11, "Introdução à Libras", "Diversidade, Inclusão e Equidade / Educação e Docência", "Diversidade e Inclusão",
     "40", "30", "10/02/20", "introducao-a-libras", "4.9", "300"),
    (99, "Curso sem nenhuma matrícula", "Inovação", "", "10", "30", "01/01/22", "curso-sem-nenhuma-matricula", "0", "0"),
]

SITUACOES = ["Concluida", "Desistente", "Reprovado", "Trancada"]


def _quadrado(cx: float, cy: float, r: float = 0.4) -> list:
    """Anel no sentido ANTI-horário (padrão GeoJSON do IBGE), para exercitar a correção de orientação."""
    return [[cx - r, cy - r], [cx + r, cy - r], [cx + r, cy + r], [cx - r, cy + r], [cx - r, cy - r]]


def gerar(pasta: Path, semente: int = 42, pessoas: int = 400) -> dict:
    """Gera o conjunto completo em ``pasta`` e devolve as contagens esperadas."""
    rnd = random.Random(semente)
    pasta = Path(pasta)
    (pasta / "ibge").mkdir(parents=True, exist_ok=True)
    (pasta / "catalogo").mkdir(parents=True, exist_ok=True)
    (pasta / "inep").mkdir(parents=True, exist_ok=True)
    (pasta / "siape").mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ INEP (acesso digital) e SIAPE
    with open(pasta / "inep" / "acesso_digital_municipios.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["cod_ibge", "escolas", "alunos", "pct_internet_alunos", "pct_banda_larga", "pct_computador_alunos",
                    "pct_laboratorio", "indice_digital", "faixa_digital", "ano_censo"])
        for i, m in enumerate(MUNICIPIOS):
            v = 0.3 + 0.07 * i
            w.writerow([m[0], 10 + i, 1000 * (i + 1), v, min(1, v + 0.1), v, max(0, v - 0.2),
                        round((v + min(1, v + 0.1) + v + max(0, v - 0.2)) / 4 * 100, 2), FAIXAS_DIGITAL[i // 2], 2024])
    with open(pasta / "siape" / "servidores_por_orgao.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["cod_org", "orgao", "orgao_superior", "servidores", "referencia"])
        for o in ORGAOS_SIAPE:
            w.writerow([*o, "2026-09"])

    # ------------------------------------------------------------------ IBGE
    with open(pasta / "ibge" / "municipios.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["cod_ibge", "municipio", "uf", "uf_nome", "regiao", "regiao_sigla", "regiao_intermediaria",
                    "regiao_imediata", "populacao", "populacao_censo2022", "pib_mil_reais", "pib_per_capita",
                    "ano_populacao", "ano_pib"])
        for cod, nome, uf, uf_nome, reg, _cap, pop, pib in MUNICIPIOS:
            censo = int(pop * 0.95)
            w.writerow([cod, nome, uf, uf_nome, reg, REGIAO_SIGLA[reg], nome, nome, pop, censo, pib,
                        pib * 1000 / censo, 2026, 2023])
    ufs = sorted({(m[0] // 100000, m[2]) for m in MUNICIPIOS})
    with open(pasta / "ibge" / "raca_uf_censo2022.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["cod_uf", "raca", "populacao"])
        for cod_uf, _uf in ufs:
            total = 1_000_000
            partes = {"Branca": 0.40, "Preta": 0.10, "Parda": 0.48, "Amarela": 0.01, "Indígena": 0.01}
            w.writerow([cod_uf, "Total", total])
            for raca, frac in partes.items():
                w.writerow([cod_uf, raca, int(total * frac)])
    feats_uf, feats_mun = [], []
    for i, (cod_uf, _uf) in enumerate(ufs):
        feats_uf.append({"type": "Feature", "properties": {"codarea": str(cod_uf)},
                         "geometry": {"type": "Polygon", "coordinates": [_quadrado(-60 + 3 * i, -10, 1.4)]}})
    for i, m in enumerate(MUNICIPIOS):
        feats_mun.append({"type": "Feature", "properties": {"codarea": str(m[0])},
                          "geometry": {"type": "Polygon", "coordinates": [_quadrado(-60 + 1.5 * i, -15)]}})
    (pasta / "ibge" / "malha_uf.json").write_text(json.dumps({"type": "FeatureCollection", "features": feats_uf}), "utf-8")
    (pasta / "ibge" / "malha_municipios.json").write_text(
        json.dumps({"type": "FeatureCollection", "features": feats_mun}), "utf-8")

    # ------------------------------------------------------------------ catálogo
    cab = ("ID do Curso|Nome do Curso|Eixos Temáticos|Competências|Certificador|Conteudista|Carga Horária (h)|"
           "Disponibilidade (Dias)|Tipo de Oferta|Apresentação|Público-Alvo|Conteúdo Programático|Data de Lançamento")
    linhas = [cab]
    api = ["id_curso|tx_slug|media_avaliacao|total_avaliacoes|tx_idioma|tx_nome_curso"]
    for cid, nome, eixos, comp, ch, disp, lanc, slug, nota, n_aval in CATALOGO:
        linhas.append("|".join([str(cid), nome, eixos, comp, "Enap - Escola Nacional de Administração Pública", "Enap",
                                ch, disp, "Curso Aberto", "Apresentação de teste.", "Servidores públicos.",
                                "1 Módulo único", lanc]))
        api.append("|".join([str(cid), slug, nota, n_aval, "Português", nome]))
    (pasta / "catalogo" / "catalogo_cursos.csv").write_text("\n".join(linhas) + "\n", encoding="utf-8")
    (pasta / "catalogo" / "catalogo_api.csv").write_text("\n".join(api) + "\n", encoding="utf-8")

    # ------------------------------------------------------------------ matrículas
    registros = []
    dias = (ULTIMO_DIA_COMPLETO - INICIO).days
    pesos_cursos = [c[5] for c in CURSOS]
    seq = 0
    for pid in range(pessoas):
        cod_pessoa = f"p{pid:06d}"
        sexo = rnd.choices(["feminino", "masculino", "outro"], [0.55, 0.42, 0.03])[0]
        raca = rnd.choices(["Branca", "Parda", "Preta", "Amarela", "Indigena", "Não quero informar", ""],
                           [0.38, 0.30, 0.10, 0.02, 0.01, 0.04, 0.15])[0]
        idade = rnd.choice([rnd.randint(18, 70)] * 9 + [-5])           # 10% com idade inválida
        mun = rnd.choice(MUNICIPIOS)
        if pid % 50 == 0:                                                # alguns sem município/UF
            uf, municipio = "", ""
        elif pid % 77 == 0:                                              # município que não existe no IBGE
            uf, municipio = "SP", "Cidade Fantasma"
        else:
            uf, municipio = mun[2], GRAFIA_MATRICULA.get(mun[0], mun[1])
        servidor = rnd.random() < 0.5
        for _ in range(rnd.choices([1, 2, 3, 4], [0.5, 0.25, 0.15, 0.10])[0]):
            seq += 1
            curso = rnd.choices(CURSOS, pesos_cursos)[0]
            dia = INICIO + dt.timedelta(days=rnd.randint(0, dias))
            hora = dt.time(rnd.randint(0, 23), rnd.randint(0, 59), rnd.randint(0, 59))
            ts = dt.datetime.combine(dia, hora)
            em_andamento = (ULTIMO_DIA_COMPLETO - dia).days < 30
            sit = "Não Concluído" if em_andamento else rnd.choices(SITUACOES, [0.5, 0.4, 0.05, 0.05])[0]
            registros.append(_linha(seq, ts, curso, sit, cod_pessoa, sexo, idade, raca, uf, municipio, servidor, rnd))
    # matrículas do dia do arquivo (madrugada): dia PARCIAL
    for i in range(5):
        seq += 1
        ts = dt.datetime.combine(DATA_ARQUIVO, dt.time(1, 10 + i))
        registros.append(_linha(seq, ts, CURSOS[0], "Não Concluído", f"p{i:06d}", "feminino", 30, "Parda",
                                "DF", "Brasília", True, rnd))

    nome = f"{DATA_ARQUIVO:%Y%m%d}_escolavirtual_dadosabertos_matriculas_utf8"
    corpo = ["|".join(COLUNAS)] + ["|".join(r) for r in registros]
    corpo.insert(len(corpo) // 2, "linha|quebrada|com|poucos|campos")   # 1 linha malformada
    arq = pasta / f"{nome}.rar"
    with zipfile.ZipFile(arq, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{nome}.csv", "\n".join(corpo) + "\n")

    validos = [dict(zip(COLUNAS, r, strict=True)) for r in registros]
    return {
        "arquivo": arq,
        "linhas_validas": len(registros),
        "linhas_malformadas": 1,
        "pessoas": len({r["codigo_pessoa"] for r in validos}),
        "registros": validos,
        "ultimo_dia_completo": ULTIMO_DIA_COMPLETO,
        "data_arquivo": DATA_ARQUIVO,
    }


def _linha(seq, ts, curso, sit, pessoa, sexo, idade, raca, uf, municipio, servidor, rnd) -> list[str]:
    cod, nome, tematica, conteudista, ch, _peso = curso
    turma = f"t{cod[-3:]}{ts.year}"
    return [
        f"m{seq:08d}", ts.strftime("%Y-%m-%d %H:%M:%S.000"), cod, nome, turma, f"{nome} - Turma {ts.year}",
        "A distância", ch, f"{ts.year}-01-01", f"{ts.year}-12-31", ts.strftime("%Y-%m-%d %H:%M:%S.000"),
        (ts + dt.timedelta(days=30)).strftime("%Y-%m-%d 23:59:59"), conteudista, tematica, sit, pessoa, sexo,
        str(idade), rnd.choice(["Nenhuma"] * 8 + ["Física", "Sensorial, Física"]), raca,
        rnd.choice(["BR"] * 19 + ["AO"]), uf, municipio,
        INSTITUICOES[seq % len(INSTITUICOES)] if servidor else "", "Executivo" if servidor else "",
        rnd.choice(["Federal", "Estadual", "Municipal"]) if servidor else "", "", "",
    ]
