"""
Pontos de atenção: verificações automáticas da base que apontam **problemas de qualidade dos dados** e
**oportunidades de melhoria** na oferta de cursos.

Cada verificação é uma função que devolve um :class:`Ponto` (ou ``None`` quando não se aplica). Um ponto com
``ok=True`` registra uma verificação que passou, para o gestor saber o que foi checado e está em ordem.

- **Qualidade dos dados** (:data:`QUALIDADE`): olham a base inteira, sem os filtros da barra lateral, porque
  tratam da confiabilidade do arquivo de dados abertos (duplicidades, campos vazios, datas incoerentes,
  cadastros inconsistentes, dias sem registro...).
- **Oportunidades** (:data:`OPORTUNIDADES`): usam os filtros e o período escolhidos, porque tratam de
  resultados (conclusão, quedas de procura, equidade, alcance territorial, retenção...).

As regras e os limites estão documentados em ``docs/METODOLOGIA.md`` (seção "Pontos de atenção").
As funções puras (:func:`colisoes_esperadas`, :func:`variantes_de_nome`) são cobertas por testes.
"""
from __future__ import annotations

import datetime as dt
import re
import unicodedata
from dataclasses import dataclass, field
from itertools import combinations

import pandas as pd

import nucleo as nc

QUALIDADE_DADOS = "Qualidade dos dados"
OPORTUNIDADE = "Oportunidade de melhoria"
#: prioridade -> (rótulo, ícone, cor do st.badge)
PRIORIDADES = {"alta": ("Prioridade alta", ":material/error:", "red"),
               "media": ("Prioridade média", ":material/warning:", "orange"),
               "baixa": ("Informativo", ":material/info:", "blue")}


@dataclass
class Ponto:
    """Resultado de uma verificação."""
    id: str
    categoria: str
    prioridade: str            # "alta" | "media" | "baixa"
    titulo: str
    resumo: str                # a constatação, com números
    impacto: str = ""          # por que importa
    recomendacao: str = ""     # o que fazer
    exemplos: pd.DataFrame | None = field(default=None, repr=False)
    ok: bool = False           # verificação sem problema encontrado


def _pl(qtd: int, singular: str, plural: str) -> str:
    """``_pl(1, "curso", "cursos") == "1 curso"``; usa separador de milhar."""
    return f"{nc.n(qtd)} {singular if qtd == 1 else plural}"


def _ok(id_: str, categoria: str, titulo: str, resumo: str) -> Ponto:
    return Ponto(id_, categoria, "baixa", titulo, resumo, ok=True)


# ============================================================================ funções puras
def colisoes_esperadas(n: int, digitos_hex: int) -> float:
    """
    Pares de itens distintos que, por acaso, recebem o mesmo código aleatório de ``digitos_hex`` dígitos
    hexadecimais ("paradoxo do aniversário"): ``n² / (2 × 16^d)``.

    >>> round(colisoes_esperadas(7_000_000, 10), 1)
    22.3
    """
    return n * n / (2 * 16 ** digitos_hex)


_STOP = {"de", "da", "do", "das", "dos", "e", "a", "o", "em", "para", "-", "/"}


def _tokens(nome: str) -> set[str]:
    s = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower()
    return {t for t in re.split(r"[^a-z0-9]+", s) if t and t not in _STOP}


def variantes_de_nome(nomes: list[str], limiar: float = 0.6) -> list[tuple[str, str, float]]:
    """
    Pares de nomes que provavelmente são a mesma instituição escrita de formas diferentes: semelhança de
    Jaccard entre as palavras (sem acentos e sem "de/da/do") >= ``limiar``, ou as palavras de um contidas
    nas do outro (com pelo menos 2 palavras). Devolve (nome1, nome2, semelhança), do mais parecido ao menos.

    >>> variantes_de_nome(["Receita Federal do Brasil", "Secretaria Especial da Receita Federal do Brasil", "Anvisa"])
    [('Receita Federal do Brasil', 'Secretaria Especial da Receita Federal do Brasil', 0.6)]
    """
    toks = {n: _tokens(n) for n in nomes if n}
    pares = []
    for a, b in combinations(sorted(toks), 2):
        ta, tb = toks[a], toks[b]
        if not ta or not tb:
            continue
        jac = len(ta & tb) / len(ta | tb)
        contido = min(len(ta), len(tb)) >= 2 and (ta <= tb or tb <= ta)
        if jac >= limiar or contido:
            pares.append((a, b, round(jac, 2)))
    return sorted(pares, key=lambda p: -p[2])


# ============================================================================ qualidade dos dados
def q_atualizacao(ref: dt.date) -> Ponto:
    """A base está atualizada? A última carga perdeu linhas em relação à anterior? Houve linhas rejeitadas?"""
    h = nc.q("SELECT * FROM historico_cargas ORDER BY carregado_em DESC LIMIT 2")
    ult = h.iloc[0]
    arquivo = pd.to_datetime(ult.data_arquivo).date()
    atraso = (dt.date.today() - arquivo).days
    titulo = "Atualização da base"
    if len(h) > 1 and ult.linhas < h.iloc[1].linhas:
        perda = int(h.iloc[1].linhas - ult.linhas)
        return Ponto("atualizacao", QUALIDADE_DADOS, "alta", titulo,
                     f"A carga de {arquivo:%d/%m/%Y} tem **{nc.n(perda)} linhas a menos** que a anterior.",
                     "O arquivo é um retrato completo do histórico e só deveria crescer; perder linhas indica "
                     "exclusão de registros ou exportação incompleta.",
                     "Comparar com o arquivo do dia seguinte e, se persistir, informar a equipe responsável pelos "
                     "dados abertos.", h)
    if atraso > 2:
        return Ponto("atualizacao", QUALIDADE_DADOS, "alta", titulo,
                     f"O arquivo carregado é de {arquivo:%d/%m/%Y}, **{atraso} dias atrás**.",
                     "Os números do painel não refletem os últimos dias.",
                     "Verificar o log do contêiner (docker compose logs) e data/logs; para rodar agora: "
                     "docker compose exec bi-evg python bi/atualizar.py.", h)
    if ult.linhas_rejeitadas:
        return Ponto("atualizacao", QUALIDADE_DADOS, "baixa", titulo,
                     f"Base atualizada (arquivo de {arquivo:%d/%m/%Y}); **{nc.n(ult.linhas_rejeitadas)} linha(s) "
                     f"rejeitada(s)** na carga por formato inválido, de {nc.n(ult.linhas)}.",
                     "Impacto desprezível nos números, mas indica registros malformados no arquivo de origem.",
                     "Nenhuma ação necessária enquanto o número continuar irrisório (a carga é abortada acima de 5%).")
    return _ok("atualizacao", QUALIDADE_DADOS, titulo, f"Base atualizada (arquivo de {arquivo:%d/%m/%Y}), sem linhas rejeitadas.")


def q_codigos(ref: dt.date) -> Ponto:
    """Códigos anonimizados repetidos (colisão do hash de anonimização)."""
    # agrupa pelo hash numérico dos códigos: dá o mesmo resultado (colisão de hash de 64 bits é desprezível)
    # e é dezenas de vezes mais rápido que agrupar texto em 24 milhões de linhas
    k = nc.q1("""SELECT count(*) - count(DISTINCT hash(cod_matricula)) AS dup_mat,
                        count(DISTINCT hash(codigo_pessoa)) AS pessoas, count(*) AS total,
                        max(length(codigo_pessoa)) AS dig_p, max(length(cod_matricula)) AS dig_m
                 FROM matriculas""")
    incons = nc.q1("""SELECT count(*) AS n FROM (SELECT hash(codigo_pessoa) FROM matriculas GROUP BY 1
                      HAVING count(DISTINCT sexo) > 1 OR count(DISTINCT raca) > 1)""").n
    titulo = "Códigos anonimizados repetidos"
    if not k.dup_mat and not incons:
        return _ok("codigos", QUALIDADE_DADOS, titulo, "Nenhum código de matrícula repetido; cadastros de pessoa coerentes.")
    esp_m = colisoes_esperadas(int(k.total), int(k.dig_m))
    esp_p = colisoes_esperadas(int(k.pessoas), int(k.dig_p))
    texto_pessoas = (f"{nc.n(incons)} códigos de pessoa têm sexo ou cor/raça diferentes entre matrículas, o que pode ser "
                     f"atualização do cadastro ou duas pessoas com o mesmo código (o acaso prevê ~{nc.n(esp_p)} pares "
                     "assim)") if incons else "os cadastros de pessoa são coerentes"
    if not k.dup_mat:
        return Ponto("codigos", QUALIDADE_DADOS, "baixa", titulo,
                     f"Nenhum código de matrícula repetido, mas {texto_pessoas}.",
                     "Impacto desprezível: afeta só o perfil (sexo, cor/raça) atribuído a essas pessoas.",
                     "Nenhuma ação necessária; os indicadores de perfil usam o valor de cada matrícula.")
    ex = nc.q("""WITH d AS (SELECT hash(cod_matricula) AS h FROM matriculas GROUP BY 1 HAVING count(*) > 1)
                 SELECT cod_matricula, count(*) AS registros, count(DISTINCT codigo_pessoa) AS pessoas,
                        count(DISTINCT cod_curso) AS cursos, min(dia_matricula) AS primeira, max(dia_matricula) AS ultima
                 FROM matriculas WHERE hash(cod_matricula) IN (SELECT h FROM d)
                 GROUP BY 1 ORDER BY ultima DESC LIMIT 200""")
    return Ponto("codigos", QUALIDADE_DADOS, "baixa", titulo,
                 f"**{nc.n(k.dup_mat)} códigos de matrícula** aparecem em mais de um registro, quase sempre com "
                 f"pessoas e cursos diferentes. Com códigos de {k.dig_m} dígitos hexadecimais e {nc.compacto(k.total)} "
                 f"matrículas, o acaso já produziria ~{nc.n(esp_m)} repetições: é **colisão do hash de anonimização**, "
                 f"não duplicidade. Para pessoas, o acaso prevê ~{nc.n(esp_p)} pares de pessoas diferentes com o mesmo "
                 f"código; {texto_pessoas}.",
                 "Impacto desprezível nos totais (milésimos de ponto percentual), mas contagens de pessoas distintas "
                 "e o histórico de \"primeira matrícula\" ficam ligeiramente imprecisos.",
                 "Sugerir à equipe de dados abertos códigos anonimizados mais longos (ex.: 16 dígitos), o que torna "
                 "a colisão praticamente impossível. Não use cod_matricula como chave única.", ex)


def q_repetidas(ref: dt.date) -> Ponto:
    """Mesma pessoa inscrita mais de uma vez no mesmo curso no mesmo dia."""
    ex = nc.q("""WITH g AS (SELECT any_value(cod_curso) AS cod_curso, count(*) AS n FROM matriculas
                            GROUP BY hash(codigo_pessoa, cod_curso, dia_matricula) HAVING count(*) > 1)
                 SELECT d.nome_curso AS curso, count(*) AS grupos, sum(n - 1)::BIGINT AS extras
                 FROM g JOIN dim_curso d USING (cod_curso) GROUP BY 1 ORDER BY extras DESC""")
    titulo = "Inscrições repetidas no mesmo dia"
    if ex.empty:
        return _ok("repetidas", QUALIDADE_DADOS, titulo, "Nenhuma pessoa inscrita duas vezes no mesmo curso no mesmo dia.")
    extras = int(ex.extras.sum())
    return Ponto("repetidas", QUALIDADE_DADOS, "baixa", titulo,
                 f"**{nc.n(extras)} matrículas extras** de pessoas que se inscreveram mais de uma vez no mesmo curso "
                 f"no mesmo dia ({nc.n(len(ex))} cursos).",
                 "Infla levemente as matrículas desses cursos e pode indicar clique duplo, reinscrição após "
                 "desistência ou falha da plataforma.",
                 "Verificar na plataforma se a reinscrição no mesmo dia deveria ser bloqueada. Para contar alunos, "
                 "use pessoas distintas.", ex.head(50))


def q_dias_anomalos(ref: dt.date) -> Ponto:
    """Dias com volume muito abaixo do normal para o dia da semana (indisponibilidade ou falha de exportação)."""
    an = nc.q("""
        WITH d AS (SELECT dia_matricula AS dia, count(*) AS n FROM matriculas
                   WHERE dia_matricula BETWEEN ?::DATE - INTERVAL 800 DAY AND ? GROUP BY 1),
        cal AS (SELECT range::DATE AS dia FROM range((SELECT min(dia) FROM d), (SELECT max(dia) FROM d) + INTERVAL 1 DAY,
                                                     INTERVAL 1 DAY)),
        s AS (SELECT cal.dia, coalesce(d.n, 0) AS n FROM cal LEFT JOIN d USING (dia)),
        e AS (SELECT dia, n, avg(n) OVER (PARTITION BY isodow(dia) ORDER BY dia ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING)
                     AS esperado FROM s)
        SELECT dia, n AS matriculas, round(esperado) AS esperado FROM e
        WHERE esperado >= 200 AND n < 0.15 * esperado ORDER BY dia DESC""", [ref, ref])
    titulo = "Dias sem registro de matrículas"
    if an.empty:
        return _ok("dias_anomalos", QUALIDADE_DADOS, titulo, "Nenhum dia com matrículas muito abaixo do normal nos últimos ~2 anos.")
    recentes = an[pd.to_datetime(an.dia) >= pd.Timestamp(ref - dt.timedelta(days=90))]
    perdidas = float((an.esperado - an.matriculas).sum())
    return Ponto("dias_anomalos", QUALIDADE_DADOS, "media" if len(recentes) else "baixa", titulo,
                 f"**{_pl(len(an), 'dia', 'dias')}** nos últimos ~2 anos com menos de 15% das matrículas esperadas"
                 + (f", {len(recentes)} deles nos últimos 90 dias" if len(recentes) else "")
                 + f" (cerca de {nc.compacto(perdidas)} matrículas a menos que o normal).",
                 "Provável indisponibilidade da plataforma ou falha na exportação. Esses dias derrubam as "
                 "comparações MoM/YoY do mês em que caem e distorcem linhas de base de campanhas.",
                 "Confirmar com a equipe técnica o que houve nessas datas e registrar a explicação; evite esses dias "
                 "como base de campanhas e leia com cuidado a variação dos meses afetados.", an)


def q_completude(ref: dt.date) -> Ponto:
    """Campos demográficos e geográficos não informados (base: últimos 12 meses)."""
    ini = ref - dt.timedelta(days=364)
    k = nc.q1("""
        SELECT count(*) AS total,
               avg((raca IS NULL OR raca = 'Não quero informar')::INT)                AS raca,
               avg((uf_pessoa IS NULL)::INT)                                           AS uf,
               avg((municipio_pessoa IS NOT NULL AND cod_ibge IS NULL)::INT)           AS municipio_ibge,
               avg((idade IS NULL OR idade NOT BETWEEN 14 AND 100)::INT)               AS idade,
               avg((sexo IS NULL)::INT)                                                AS sexo,
               avg((deficiencia IS NULL)::INT)                                         AS deficiencia,
               avg((esfera IS NULL)::INT) FILTER (WHERE vinculo = 'Servidor público')  AS esfera
        FROM matriculas WHERE dia_matricula BETWEEN ? AND ?""", [ini, ref])
    campos = [("Cor/raça (vazio ou \"não quero informar\")", k.raca), ("UF/município do aluno", k.uf),
              ("Município sem correspondência no IBGE", k.municipio_ibge), ("Idade vazia ou fora de 14–100", k.idade),
              ("Sexo", k.sexo), ("Deficiência", k.deficiencia), ("Esfera (entre servidores)", k.esfera)]
    tab = pd.DataFrame([{"campo": c, "pct": 0.0 if pd.isna(v) else float(v)} for c, v in campos])
    por_ano = nc.q("""SELECT ano, avg((raca IS NULL OR raca = 'Não quero informar')::INT) AS pct_raca_vazia,
                             avg((uf_pessoa IS NULL)::INT) AS pct_uf_vazia
                      FROM matriculas WHERE ano >= ? GROUP BY 1 ORDER BY 1""", [ref.year - 4])
    tab.attrs["por_ano"] = por_ano
    pior = tab.sort_values("pct", ascending=False).iloc[0]
    titulo = "Campos não informados"
    if pior.pct < 0.02:
        return _ok("completude", QUALIDADE_DADOS, titulo, "Todos os campos principais com menos de 2% de vazios.")
    prioridade = "media" if k.raca >= 0.15 or k.uf >= 0.10 else "baixa"
    return Ponto("completude", QUALIDADE_DADOS, prioridade, titulo,
                 f"Nos últimos 12 meses, **{nc.pct(k.raca)} das matrículas não têm cor/raça declarada** e "
                 f"{nc.pct(k.uf)} não têm UF/município; entre servidores, {nc.pct(k.esfera)} não informam a esfera.",
                 "Indicadores de raça, alcance territorial e esfera são calculados só sobre quem informou; se quem "
                 "não informa tem perfil diferente, os percentuais ficam enviesados.",
                 "Avaliar tornar UF/município obrigatórios no cadastro e explicar, no formulário, por que a "
                 "cor/raça é pedida (políticas de equidade), mantendo a opção de não informar.", tab)


def q_horario(ref: dt.date) -> Ponto:
    """Matrículas antigas registradas sem horário (00:00:00)."""
    por_ano = nc.q("""SELECT ano, count(*) AS matriculas,
                             avg((strftime(dt_matricula, '%H:%M:%S') = '00:00:00')::INT) AS pct_sem_hora
                      FROM matriculas GROUP BY 1 ORDER BY 1""")
    afetados = por_ano[por_ano.pct_sem_hora > 0.5]
    titulo = "Horário da matrícula ausente nos registros antigos"
    if afetados.empty:
        return _ok("horario", QUALIDADE_DADOS, titulo, "Todas as matrículas têm horário registrado.")
    ate = int(afetados.ano.max())
    total = int((afetados.matriculas * afetados.pct_sem_hora).sum())
    return Ponto("horario", QUALIDADE_DADOS, "baixa", titulo,
                 f"Até {ate}, as matrículas foram gravadas só com a data (horário 00:00:00): "
                 f"**{nc.compacto(total)} registros**.",
                 f"O mapa de calor de dia × hora (Visão geral) fica distorcido se o período incluir {ate} ou antes: "
                 "tudo aparece à meia-noite.",
                 f"Use análises de horário só a partir de {ate + 1}. Nenhuma correção possível na origem.",
                 por_ano[por_ano.ano <= ate + 1])


def q_datas(ref: dt.date) -> Ponto:
    """
    Matrículas com data futura (depois do dia do arquivo). Datas de turma e de inscrição não são verificadas:
    a gestão das turmas não é objeto de recomendação neste painel.
    """
    k = nc.q1("SELECT count(*) FILTER (WHERE dt_matricula > ?::DATE + INTERVAL 2 DAY) AS futuras FROM matriculas",
              [ref])
    titulo = "Matrículas com data futura"
    futuras = int(k.futuras or 0)
    if not futuras:
        return _ok("datas", QUALIDADE_DADOS, titulo, "Nenhuma matrícula com data posterior à do arquivo.")
    ex = nc.q("""SELECT dia_matricula AS dia, count(*) AS matriculas FROM matriculas
                 WHERE dt_matricula > ?::DATE + INTERVAL 2 DAY GROUP BY 1 ORDER BY 1""", [ref])
    return Ponto("datas", QUALIDADE_DADOS, "media", titulo,
                 f"**{nc.n(futuras)} {_pl(futuras, 'matrícula', 'matrículas')}** com data posterior ao último dia da "
                 "base.",
                 "Datas futuras indicam erro de registro ou de fuso horário e entram nos gráficos do mês errado.",
                 "Reportar à equipe de dados abertos com os exemplos abaixo.", ex)


def q_cursos_nomes(ref: dt.date) -> Ponto:
    """Um mesmo curso com nomes diferentes ao longo do tempo."""
    ex = nc.q("""SELECT cod_curso, count(DISTINCT nome_curso) AS nomes, list(DISTINCT nome_curso) AS variantes,
                        count(*) AS matriculas
                 FROM matriculas GROUP BY 1 HAVING count(DISTINCT nome_curso) > 1 ORDER BY matriculas DESC""")
    titulo = "Cursos com mais de um nome"
    if ex.empty:
        return _ok("cursos_nomes", QUALIDADE_DADOS, titulo, "Cada curso tem um único nome na base.")
    ex["variantes"] = ex.variantes.map(lambda v: " | ".join(sorted(v)))
    return Ponto("cursos_nomes", QUALIDADE_DADOS, "baixa", titulo,
                 f"**{_pl(len(ex), 'curso aparece', 'cursos aparecem')}** com nomes diferentes (maiúsculas, pontuação, siglas, versões), "
                 f"somando {nc.compacto(ex.matriculas.sum())} matrículas.",
                 "O painel usa sempre o nome mais recente, mas a ligação com o catálogo é feita pelo nome: "
                 "variações podem deixar cursos sem eixo, avaliação e link.",
                 "Padronizar os nomes na plataforma; para análises, use o código do curso.", ex.head(100))


def q_cursos_conteudista(ref: dt.date) -> Ponto:
    """Um mesmo curso atribuído a parceiros conteudistas diferentes."""
    ex = nc.q("""SELECT cod_curso, arg_max(nome_curso, dt_matricula) AS curso,
                        list(DISTINCT conteudista) AS conteudistas, arg_max(conteudista, dt_matricula) AS atual,
                        count(*) AS matriculas
                 FROM matriculas GROUP BY 1 HAVING count(DISTINCT conteudista) > 1 ORDER BY matriculas DESC""")
    titulo = "Cursos com mais de um parceiro conteudista"
    if ex.empty:
        return _ok("cursos_conteudista", QUALIDADE_DADOS, titulo, "Cada curso tem um único parceiro conteudista na base.")
    ex["conteudistas"] = ex.conteudistas.map(lambda v: " | ".join(sorted(x for x in v if x)))
    return Ponto("cursos_conteudista", QUALIDADE_DADOS, "media", titulo,
                 f"**{_pl(len(ex), 'curso tem', 'cursos têm')}** matrículas atribuídas a mais de um parceiro conteudista, somando "
                 f"{nc.compacto(ex.matriculas.sum())} matrículas. Ex.: \"{ex.curso.iloc[0]}\" aparece como "
                 f"{ex.conteudistas.iloc[0]}.",
                 "Cada matrícula guarda o parceiro conteudista registrado na época; a página Parceiros Conteudistas soma por esse "
                 "registro. Quando a autoria muda (ou é corrigida), o volume do parceiro fica dividido entre nomes.",
                 "Confirmar se a mudança foi real (transferência de autoria) ou correção de cadastro e, neste caso, "
                 "pedir a correção retroativa na origem.", ex.head(100))


def q_variantes_conteudista(ref: dt.date) -> Ponto:
    """Parceiros Conteudistas com nomes parecidos (provável mesma instituição grafada de formas diferentes)."""
    cont = nc.q("SELECT conteudista, count(*) AS matriculas FROM matriculas WHERE conteudista IS NOT NULL GROUP BY 1")
    volume = dict(zip(cont.conteudista, cont.matriculas, strict=True))
    pares = variantes_de_nome(cont.conteudista.tolist())
    titulo = "Parceiros Conteudistas com grafias diferentes"
    if not pares:
        return _ok("variantes_conteudista", QUALIDADE_DADOS, titulo, "Nenhum par de parceiros conteudistas com nomes suspeitosamente parecidos.")
    ex = pd.DataFrame([{"nome_1": a, "matriculas_1": volume[a], "nome_2": b, "matriculas_2": volume[b],
                        "semelhanca": s} for a, b, s in pares])
    return Ponto("variantes_conteudista", QUALIDADE_DADOS, "media", titulo,
                 f"**{_pl(len(pares), 'par', 'pares')}** de parceiros conteudistas com nomes muito parecidos, que podem ser a mesma instituição. "
                 f"Ex.: \"{pares[0][0]}\" e \"{pares[0][1]}\".",
                 "O volume e o ranking do parceiro ficam divididos entre as grafias.",
                 "Revisar a lista: se forem a mesma instituição, incluir a grafia em tabelas/conteudistas_padronizacao.csv "
                 "(vale na próxima carga ou com bi/atualizar.py --reprocessar) e pedir a padronização do cadastro na "
                 "plataforma. Alguns pares são instituições diferentes de nome parecido, então confira antes.", ex)


def q_carga_horaria(ref: dt.date) -> Ponto:
    """Cursos sem carga horária."""
    ex = nc.q("""SELECT arg_max(nome_curso, dt_matricula) AS curso, count(*) AS matriculas
                 FROM matriculas WHERE carga_horaria IS NULL OR carga_horaria <= 0 GROUP BY cod_curso ORDER BY 2 DESC""")
    titulo = "Carga horária ausente"
    if ex.empty:
        return _ok("carga_horaria", QUALIDADE_DADOS, titulo, "Todos os cursos têm carga horária.")
    return Ponto("carga_horaria", QUALIDADE_DADOS, "baixa", titulo,
                 f"**{_pl(len(ex), 'curso', 'cursos')}** ({nc.compacto(ex.matriculas.sum())} matrículas) sem carga horária ou com zero.",
                 "Impede calcular horas de capacitação ofertadas, um indicador comum em relatórios de gestão.",
                 "Completar a carga horária desses cursos na plataforma.", ex.head(50))


def q_catalogo(ref: dt.date) -> Ponto | None:
    """Cursos procurados fora do catálogo público e itens do catálogo sem correspondência na base."""
    if not nc.tem_catalogo():
        return None
    ini = ref - dt.timedelta(days=89)
    fora = nc.q("""SELECT arg_max(m.nome_curso, m.dt_matricula) AS curso, arg_max(m.conteudista, m.dt_matricula) AS conteudista,
                          count(*) AS matriculas_90d
                   FROM matriculas m LEFT JOIN curso_catalogo cc USING (cod_curso)
                   WHERE cc.cod_curso IS NULL AND m.dia_matricula BETWEEN ? AND ?
                   GROUP BY m.cod_curso ORDER BY matriculas_90d DESC""", [ini, ref])
    sem_base = nc.q("""SELECT count(*) AS n FROM catalogo c
                       WHERE NOT EXISTS (SELECT 1 FROM curso_catalogo cc WHERE cc.id_catalogo = c.id_catalogo)""").n.iloc[0]
    titulo = "Cursos fora do catálogo público"
    if fora.empty and not sem_base:
        return _ok("catalogo", QUALIDADE_DADOS, titulo, "Todos os cursos com matrícula recente estão no catálogo público.")
    return Ponto("catalogo", QUALIDADE_DADOS, "baixa", titulo,
                 f"**{_pl(len(fora), 'curso', 'cursos')} com matrícula nos últimos 90 dias** ({nc.compacto(fora.matriculas_90d.sum())} "
                 f"matrículas) não foram encontrados no catálogo público; e {nc.n(sem_base)} cursos do catálogo não "
                 "têm correspondência na base de matrículas.",
                 "Podem ser programas exclusivos (esperado) ou nomes divergentes entre catálogo e matrícula; estes "
                 "ficam sem eixo temático, avaliação e link no painel.",
                 "Conferir a lista: se o curso é público, alinhar o nome no catálogo e na plataforma.", fora.head(100))


QUALIDADE = [q_atualizacao, q_dias_anomalos, q_completude, q_datas, q_cursos_conteudista, q_variantes_conteudista,
             q_codigos, q_repetidas, q_horario, q_cursos_nomes, q_carga_horaria, q_catalogo]


# ============================================================================ oportunidades de melhoria
def o_conclusao(f: nc.Filtros, ref: dt.date) -> Ponto | None:
    """Cursos muito procurados com conclusão baixa."""
    w, p = f.where()
    c = nc.q(f"""SELECT cod_curso, arg_max(nome_curso, dt_matricula) AS curso, count(*) AS matriculas,
                        count(*) FILTER (WHERE {nc.FINALIZADA}) AS encerradas,
                        avg(concluiu::INT) FILTER (WHERE {nc.FINALIZADA}) AS conclusao,
                        avg((situacao = 'Desistente')::INT) FILTER (WHERE {nc.FINALIZADA}) AS desistencia
                 FROM matriculas {w} GROUP BY 1""", p)
    c = c[c.encerradas >= 100]
    if len(c) < 8:
        return None
    media = (c.conclusao * c.encerradas).sum() / c.encerradas.sum()
    corte_vol, corte_conc = max(c.matriculas.quantile(0.75), 200), c.conclusao.quantile(0.25)
    alvo = c[(c.matriculas >= corte_vol) & (c.conclusao <= corte_conc)].sort_values("matriculas", ascending=False)
    titulo = "Cursos muito procurados com conclusão baixa"
    if alvo.empty:
        return _ok("conclusao", OPORTUNIDADE, titulo, "Nenhum curso de grande procura entre os de menor conclusão.")
    ganho = float(((media - alvo.conclusao).clip(lower=0) * alvo.encerradas).sum())
    alvo = alvo.assign(media_plataforma=media)
    return Ponto("conclusao", OPORTUNIDADE, "alta" if len(alvo) >= 3 else "media", titulo,
                 f"**{_pl(len(alvo), 'curso está', 'cursos estão')}** entre os 25% mais procurados e entre os 25% de menor conclusão "
                 f"(até {nc.pct(corte_conc)}, contra {nc.pct(media)} na média). Se chegassem à média, seriam "
                 f"**~{nc.compacto(ganho)} conclusões a mais** no período.",
                 "São os cursos em que melhorar a experiência rende mais certificados com o mesmo público.",
                 "Revisar com os parceiros conteudistas a duração, a carga de avaliações e o ponto em que os alunos desistem; "
                 "considerar dividir cursos longos em módulos e lembretes de prazo.",
                 alvo[["curso", "matriculas", "conclusao", "desistencia", "media_plataforma"]].head(30))


def o_quedas_cursos(f: nc.Filtros, ref: dt.date) -> Ponto | None:
    """Cursos relevantes com queda forte frente ao mesmo período do ano anterior."""
    w, p = f.where()
    c = nc.q(f"SELECT cod_curso, arg_max(nome_curso, dt_matricula) AS curso, count(*) AS matriculas FROM matriculas {w} GROUP BY 1", p)
    c = nc.com_variacoes(c, "cod_curso", nc.variacoes_por(f, "cod_curso", ref), "matriculas")
    alvo = c[(c.n_ano_ant >= 500) & (c.yoy <= -0.3)].sort_values("n_ano_ant", ascending=False)
    titulo = "Cursos em queda frente ao ano anterior"
    if alvo.empty:
        return _ok("quedas_cursos", OPORTUNIDADE, titulo, "Nenhum curso relevante com queda de 30% ou mais frente ao ano anterior.")
    perda = int((alvo.n_ano_ant - alvo.matriculas).sum())
    return Ponto("quedas_cursos", OPORTUNIDADE, "media", titulo,
                 f"Queda de 30% ou mais em **{_pl(len(alvo), 'curso', 'cursos')}** com ao menos 500 matrículas no mesmo "
                 f"período do ano anterior: **{nc.compacto(perda)} matrículas a menos**.",
                 "Queda forte pode indicar conteúdo desatualizado, fim de obrigatoriedade, concorrência de um curso "
                 "novo ou perda de divulgação.",
                 "Checar se o curso continua relevante (legislação, sistemas), se perdeu destaque na vitrine ou se foi "
                 "substituído; avaliar atualização ou nova campanha.",
                 alvo[["curso", "matriculas", "n_ano_ant", "yoy"]].head(30))


def o_quedas_conteudistas(f: nc.Filtros, ref: dt.date) -> Ponto | None:
    """Parceiros Conteudistas relevantes com queda frente ao ano anterior."""
    chave = "coalesce(conteudista, '(sem conteudista)')"
    w, p = f.where()
    c = nc.q(f"SELECT {chave} AS conteudista, count(*) AS matriculas FROM matriculas {w} GROUP BY 1", p)
    c = nc.com_variacoes(c, "conteudista", nc.variacoes_por(f, chave, ref), "matriculas")
    alvo = c[(c.n_ano_ant >= 2000) & (c.yoy <= -0.2)].sort_values("n_ano_ant", ascending=False)
    titulo = "Parceiros conteudistas em queda"
    if alvo.empty:
        return _ok("quedas_conteudistas", OPORTUNIDADE, titulo, "Nenhum parceiro conteudista relevante com queda de 20% ou mais.")
    return Ponto("quedas_conteudistas", OPORTUNIDADE, "media", titulo,
                 f"Queda de 20% ou mais em **{_pl(len(alvo), 'conteudista', 'conteudistas')}** com ao menos 2 mil "
                 f"matrículas no mesmo período do ano anterior. Maior parceiro afetado: {alvo.conteudista.iloc[0]} ({nc.pct(alvo.yoy.iloc[0], sinal=True)}).",
                 "Sinal para a gestão da parceria: catálogo envelhecendo ou menor divulgação pelo próprio parceiro.",
                 "Antes de concluir, confira se a queda não é só troca de nome do parceiro (ver \"Parceiros Conteudistas com "
                 "grafias diferentes\" e \"Cursos com mais de um parceiro conteudista\"). Se for real, conversar com o parceiro "
                 "sobre atualização dos cursos e ações conjuntas de divulgação; detalhe na página Parceiros Conteudistas.", alvo[["conteudista", "matriculas", "n_ano_ant", "yoy"]])


def o_catalogo_ocioso(f: nc.Filtros, ref: dt.date) -> Ponto | None:
    """Cursos do catálogo público com pouca ou nenhuma procura no período."""
    if not nc.tem_catalogo() or f.tem_recorte():
        return None
    c = nc.q("""SELECT c.nome AS curso, c.eixo_principal, c.data_lancamento,
                       count(m.cod_curso) AS matriculas
                FROM catalogo c LEFT JOIN curso_catalogo cc USING (id_catalogo)
                LEFT JOIN matriculas m ON m.cod_curso = cc.cod_curso AND m.dia_matricula BETWEEN ? AND ?
                GROUP BY ALL ORDER BY matriculas, curso""", [f.inicio, f.fim])
    baixos = c[c.matriculas < max(10, f.dias // 10)]
    titulo = "Cursos do catálogo com pouca procura"
    if baixos.empty:
        return _ok("catalogo_ocioso", OPORTUNIDADE, titulo, "Todos os cursos do catálogo tiveram procura no período.")
    zero = int((baixos.matriculas == 0).sum())
    return Ponto("catalogo_ocioso", OPORTUNIDADE, "baixa", titulo,
                 f"**{_pl(len(baixos), 'curso do catálogo', 'cursos do catálogo')}** ({nc.pct(len(baixos) / len(c))}) tiveram menos de "
                 f"{max(10, f.dias // 10)} matrículas no período; {zero} não tiveram nenhuma (ou não foram ligados à "
                 "base pelo nome).",
                 "Cursos sem procura ocupam espaço na vitrine e no esforço de manutenção.",
                 "Avaliar retirar, atualizar ou divulgar esses cursos; conferir também se o nome no catálogo bate com "
                 "o da plataforma.", baixos.head(100))


def o_avaliacao(f: nc.Filtros, ref: dt.date) -> Ponto | None:
    """Cursos com avaliação dos alunos abaixo do padrão da Escola."""
    if not nc.tem_catalogo():
        return None
    dc = nc.cursos(nc.versao_db())
    if "avaliacao_media" not in dc:
        return None
    w, p = f.where()
    vol = nc.q(f"SELECT cod_curso, count(*) AS matriculas FROM matriculas {w} GROUP BY 1", p)
    c = dc.merge(vol, on="cod_curso")
    c = c[(c.avaliacoes >= 50) & c.avaliacao_media.notna()]
    if c.empty:
        return None
    mediana = c.avaliacao_media.median()
    alvo = c[c.avaliacao_media < min(4.5, mediana - 0.3)].sort_values("matriculas", ascending=False)
    titulo = "Cursos com avaliação abaixo do padrão"
    if alvo.empty:
        return _ok("avaliacao", OPORTUNIDADE, titulo, f"Todos os cursos com 50+ avaliações têm nota próxima da mediana ({nc.n(mediana, 1)}).")
    return Ponto("avaliacao", OPORTUNIDADE, "media" if alvo.matriculas.sum() > 5000 else "baixa", titulo,
                 f"Nota abaixo de {nc.n(min(4.5, mediana - 0.3), 1)} em **{_pl(len(alvo), 'curso', 'cursos')}** com 50+ avaliações "
                 f"(a mediana é {nc.n(mediana, 1)}), somando {nc.compacto(alvo.matriculas.sum())} matrículas no período.",
                 "Com notas concentradas perto de 5, ficar 0,3 ponto abaixo já é um sinal claro de insatisfação.",
                 "Ler os comentários dos alunos desses cursos e priorizar revisão nos de maior volume.",
                 alvo[["nome_curso", "matriculas", "avaliacao_media", "avaliacoes"]].head(30))


def o_equidade(f: nc.Filtros, ref: dt.date) -> Ponto | None:
    """Diferenças de conclusão entre mulheres e homens e entre pretos/pardos e brancos."""
    k = nc.indicadores(f, f.inicio, f.fim)
    if pd.isna(k.conc_mulheres) or pd.isna(k.conc_homens):
        return None
    g_gen = k.conc_mulheres - k.conc_homens
    g_raca = None if pd.isna(k.conc_negros) or pd.isna(k.conc_brancos) else k.conc_negros - k.conc_brancos
    tab = pd.DataFrame([{"grupo": "Mulheres", "conclusao": k.conc_mulheres}, {"grupo": "Homens", "conclusao": k.conc_homens},
                        {"grupo": "Pretos e pardos", "conclusao": k.conc_negros},
                        {"grupo": "Brancos", "conclusao": k.conc_brancos}])
    titulo = "Diferenças de conclusão por gênero e raça"
    partes = []
    if g_gen <= -0.03:
        partes.append(f"mulheres concluem **{nc.pp(g_gen)}** em relação aos homens ({nc.pct(k.conc_mulheres)} × "
                      f"{nc.pct(k.conc_homens)})")
    if g_raca is not None and g_raca <= -0.03:
        partes.append(f"pessoas pretas e pardas concluem **{nc.pp(g_raca)}** em relação às brancas")
    if not partes:
        return _ok("equidade", OPORTUNIDADE, titulo, "Taxas de conclusão semelhantes entre gêneros e entre grupos de cor/raça (diferença < 3 p.p.).")
    return Ponto("equidade", OPORTUNIDADE, "alta" if min(g_gen, g_raca or 0) <= -0.05 else "media", titulo,
                 "No período, " + "; ".join(partes) + ".",
                 "A diferença pode vir do mix de cursos (cada grupo procura cursos diferentes) ou de barreiras de "
                 "tempo e conciliação; é um tema central de equidade para a Enap.",
                 "Abrir por curso e eixo (página Perfil do público) para separar efeito de mix de barreira real; "
                 "testar prazos mais flexíveis, módulos curtos e lembretes nos cursos com maior diferença.", tab)


def o_penetracao_uf(f: nc.Filtros, ref: dt.date) -> Ponto | None:
    """UFs com alunos por habitante muito abaixo da média nacional."""
    if f.ufs or f.regioes:
        return None
    w, p = f.where(extra="uf_pessoa IS NOT NULL")
    uf = nc.q(f"SELECT uf_pessoa AS uf, count(DISTINCT codigo_pessoa) AS alunos FROM matriculas {w} GROUP BY 1", p)
    uf = uf.merge(nc.q("SELECT uf, uf_nome, regiao, populacao::DOUBLE AS habitantes FROM ibge_uf"), on="uf")
    if uf.empty:
        return None
    nacional = uf.alunos.sum() / uf.habitantes.sum() * 1e5
    uf["alunos_100k"] = uf.alunos / uf.habitantes * 1e5
    uf["indice"] = uf.alunos_100k / nacional
    uf["potencial"] = ((nacional - uf.alunos_100k).clip(lower=0) * uf.habitantes / 1e5).round()
    alvo = uf[uf.indice < 0.7].sort_values("indice")
    titulo = "Estados com baixa penetração"
    if alvo.empty:
        return _ok("penetracao_uf", OPORTUNIDADE, titulo, "Todas as UFs com pelo menos 70% da penetração nacional.")
    return Ponto("penetracao_uf", OPORTUNIDADE, "alta" if len(alvo) >= 3 else "media", titulo,
                 f"**{_pl(len(alvo), 'UF tem', 'UFs têm')}** menos de 70% da penetração nacional ({nc.n(nacional)} alunos por 100 mil "
                 f"hab.): {', '.join(alvo.uf)}. Chegar à média nacional significaria **~{nc.compacto(alvo.potencial.sum())} "
                 "alunos a mais**.",
                 "Concentram as maiores lacunas de acesso; em geral são estados do Norte e do Nordeste.",
                 "Parcerias com escolas de governo estaduais e municipais, associações de municípios e campanhas "
                 "regionais; ver a página Geografia e alcance para o recorte por município.",
                 alvo[["uf_nome", "regiao", "alunos", "alunos_100k", "indice", "potencial"]])


def o_municipios(f: nc.Filtros, ref: dt.date) -> Ponto | None:
    """Municípios grandes com penetração muito abaixo da média da sua UF."""
    w, p = f.where(extra="cod_ibge IS NOT NULL")
    m = nc.q(f"""SELECT cod_ibge, count(DISTINCT codigo_pessoa) AS alunos FROM matriculas {w} GROUP BY 1""", p)
    ib = nc.q("SELECT cod_ibge, municipio, uf, populacao::DOUBLE AS habitantes FROM ibge_municipio")
    m = ib.merge(m, on="cod_ibge", how="left").fillna({"alunos": 0})
    if m.alunos.sum() == 0:
        return None
    if f.ufs:
        m = m[m.uf.isin(f.ufs)]
    uf = m.groupby("uf").agg(a=("alunos", "sum"), h=("habitantes", "sum"))
    m["ref_uf"] = m.uf.map(uf.a / uf.h * 1e5)
    m["alunos_100k"] = m.alunos / m.habitantes * 1e5
    m["potencial"] = ((m.ref_uf - m.alunos_100k).clip(lower=0) * m.habitantes / 1e5).round()
    alvo = m[(m.habitantes >= 50_000) & (m.alunos_100k < 0.5 * m.ref_uf)].sort_values("potencial", ascending=False)
    titulo = "Municípios grandes com baixa penetração"
    if alvo.empty:
        return _ok("municipios", OPORTUNIDADE, titulo, "Nenhum município com 50 mil+ habitantes abaixo da metade da penetração da sua UF.")
    return Ponto("municipios", OPORTUNIDADE, "media", titulo,
                 f"Menos da metade da penetração média do estado em **{_pl(len(alvo), 'município', 'municípios')} com 50 mil "
                 f"habitantes ou mais**; juntos, somariam **~{nc.compacto(alvo.potencial.sum())} alunos** se chegassem a essa média. "
                 f"Maior potencial: {alvo.municipio.iloc[0]} ({alvo.uf.iloc[0]}).",
                 "São alvos concretos para parcerias locais: o público existe e está perto de quem já participa.",
                 "Contato com prefeituras e câmaras desses municípios, escolas de governo locais e consórcios.",
                 alvo[["municipio", "uf", "habitantes", "alunos", "alunos_100k", "ref_uf", "potencial"]].head(50))


def o_retencao(f: nc.Filtros, ref: dt.date) -> Ponto | None:
    """Quantos novos alunos voltam para um segundo curso em até 12 meses (toda a plataforma)."""
    ini, fim = ref - dt.timedelta(days=729), ref - dt.timedelta(days=365)
    k = nc.q1("""
        WITH p AS (SELECT codigo_pessoa, dia_matricula AS d1 FROM matriculas
                   WHERE ordem_pessoa = 1 AND dia_matricula BETWEEN ? AND ?),
             s AS (SELECT codigo_pessoa, dia_matricula AS d2 FROM matriculas WHERE ordem_pessoa = 2)
        SELECT count(*) AS novos, count(*) FILTER (WHERE s.d2 <= p.d1 + INTERVAL 365 DAY) AS voltaram
        FROM p LEFT JOIN s USING (codigo_pessoa)""", [ini, fim])
    if not k.novos:
        return None
    taxa = k.voltaram / k.novos
    titulo = "Retenção de novos alunos"
    if taxa >= 0.5:
        return _ok("retencao", OPORTUNIDADE, titulo, f"{nc.pct(taxa)} dos novos alunos fazem um segundo curso em até 12 meses.")
    return Ponto("retencao", OPORTUNIDADE, "media" if taxa < 0.35 else "baixa", titulo,
                 f"Dos alunos que chegaram à Escola entre {ini:%m/%Y} e {fim:%m/%Y}, só **{nc.pct(taxa)} fizeram um "
                 f"segundo curso em até 12 meses** ({nc.compacto(k.novos)} novos alunos).",
                 "Trazer um aluno novo custa mais do que manter quem já conhece a Escola; a maioria não volta.",
                 "Trilhas de aprendizagem, recomendação de \"próximo curso\" ao concluir e comunicação para quem "
                 "concluiu (ver \"quem faz este curso também faz\" na página Ranking de cursos). Indicador calculado "
                 "sobre toda a plataforma, sem os filtros.")


def o_concentracao(f: nc.Filtros, ref: dt.date) -> Ponto | None:
    """Dependência de poucos cursos."""
    w, p = f.where()
    c = nc.q(f"SELECT cod_curso, arg_max(nome_curso, dt_matricula) AS curso, count(*) AS matriculas FROM matriculas {w} GROUP BY 1 ORDER BY 3 DESC", p)
    if len(c) < 20:
        return None
    share = c.matriculas.head(10).sum() / c.matriculas.sum()
    titulo = "Concentração da procura"
    if share < 0.35:
        return _ok("concentracao", OPORTUNIDADE, titulo, f"Os 10 maiores cursos respondem por {nc.pct(share)} das matrículas: procura bem distribuída.")
    c["participacao"] = c.matriculas / c.matriculas.sum()
    return Ponto("concentracao", OPORTUNIDADE, "baixa", titulo,
                 f"Os **10 cursos mais procurados concentram {nc.pct(share)}** das matrículas do período, entre "
                 f"{nc.n(len(c))} cursos com procura.",
                 "Resultados muito dependentes de poucos cursos ficam vulneráveis a mudanças pontuais (fim de uma "
                 "obrigatoriedade, desatualização de um curso).",
                 "Manter esses cursos sempre atualizados e usar a audiência deles para divulgar outros cursos do "
                 "mesmo eixo.", c.head(10)[["curso", "matriculas", "participacao"]])


def o_acesso_digital(f: nc.Filtros, ref: dt.date) -> Ponto | None:
    """
    Alcance nos municípios de acesso digital muito baixo (Censo Escolar/INEP) comparado aos de acesso muito alto;
    exemplos: municípios com 20 mil habitantes ou mais nas duas faixas mais baixas, pelo potencial de novos alunos.
    """
    if f.digitais:
        return None
    dg = nc.acesso_digital_por_faixa(f)
    if len(dg) < 5 or not dg.alcance.iloc[-1]:
        return None
    titulo = "Municípios com baixo acesso digital"
    razao = dg.alcance.iloc[0] / dg.alcance.iloc[-1]
    if razao >= 0.8:
        return _ok("acesso_digital", OPORTUNIDADE, titulo,
                   f"O alcance nos municípios de acesso digital muito baixo é {nc.pct(razao, 0)} do observado nos de "
                   "acesso muito alto: diferença pequena.")
    w, par = f.where(extra="cod_ibge IS NOT NULL")
    alunos = nc.q(f"SELECT cod_ibge, count(DISTINCT codigo_pessoa) AS alunos FROM matriculas {w} GROUP BY 1", par)
    wg, pg = nc._where_geo(f)
    cond = (wg + " AND " if wg else "WHERE ") + "d.faixa_digital IN ('1. Muito baixo', '2. Baixo') AND m.populacao >= 20000"
    ex = nc.q(f"""SELECT m.cod_ibge, m.municipio, m.uf, m.populacao, d.indice_digital, d.faixa_digital
                  FROM ibge_municipio m JOIN acesso_digital_municipio d USING (cod_ibge) {cond}""", pg)
    ex = ex.merge(alunos, on="cod_ibge", how="left").fillna({"alunos": 0})
    media = dg.pes.sum() / dg.habitantes.sum() * 1e5
    ex["por_100_mil"] = ex.alunos / ex.populacao * 1e5
    ex["potencial"] = ((media - ex.por_100_mil).clip(lower=0) * ex.populacao / 1e5).round()
    ex = ex.sort_values("potencial", ascending=False).head(40).drop(columns="cod_ibge")
    b = dg.iloc[0]
    return Ponto("acesso_digital", OPORTUNIDADE, "alta" if razao < 0.5 else "media", titulo,
                 f"Nos municípios com acesso digital **muito baixo** o alcance é **{nc.pct(razao, 0)}** do observado nos "
                 f"de acesso muito alto ({nc.n(b.alcance)} × {nc.n(dg.alcance.iloc[-1])} alunos por 100 mil hab.). "
                 f"Eles têm {nc.pct(b.part_pop, 0)} da população e {nc.pct(b.part_alunos, 0)} dos alunos.",
                 "A falta de conectividade e de equipamentos limita o acesso a cursos on-line justamente onde a "
                 "capacitação do serviço público local costuma ser mais escassa.",
                 "Priorizar esses municípios em parcerias com secretarias estaduais e municipais e escolas de governo "
                 "(acesso em telecentros, escolas e unidades públicas), oferecer cursos leves para celular e "
                 "acompanhar a evolução do alcance nas faixas mais baixas.", ex)


OPORTUNIDADES = [o_conclusao, o_equidade, o_penetracao_uf, o_municipios, o_acesso_digital, o_quedas_cursos,
                 o_quedas_conteudistas, o_retencao, o_avaliacao, o_catalogo_ocioso, o_concentracao]


def executar(funcoes, *args) -> tuple[list[Ponto], list[tuple[str, str]]]:
    """Roda as verificações; uma que falhe não derruba as outras (vai para a lista de erros)."""
    pontos, erros = [], []
    for fn in funcoes:
        try:
            r = fn(*args)
        except Exception as e:  # noqa: BLE001 - o painel deve mostrar as demais verificações
            erros.append((fn.__name__, str(e)[:200]))
            continue
        if r is not None:
            pontos.append(r)
    return pontos, erros


ORDEM_PRIORIDADE = {"alta": 0, "media": 1, "baixa": 2}


def relatorio_markdown(pontos: list[Ponto], descricao_filtros: str) -> str:
    """Relatório dos pontos encontrados (sem os que passaram), para e-mail ou documento."""
    linhas = ["# Pontos de atenção: Escola Virtual.Gov", "", f"Oportunidades calculadas para: {descricao_filtros}", ""]
    for cat in (QUALIDADE_DADOS, OPORTUNIDADE):
        itens = sorted([p for p in pontos if p.categoria == cat and not p.ok], key=lambda p: ORDEM_PRIORIDADE[p.prioridade])
        if not itens:
            continue
        linhas += [f"## {cat}", ""]
        for p in itens:
            linhas += [f"### [{PRIORIDADES[p.prioridade][0]}] {p.titulo}", "", p.resumo.replace("**", ""), ""]
            if p.impacto:
                linhas += [f"- Por que importa: {p.impacto}"]
            if p.recomendacao:
                linhas += [f"- O que fazer: {p.recomendacao}"]
            linhas.append("")
    return "\n".join(linhas)
