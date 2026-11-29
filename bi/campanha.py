"""
Análise de efeito de campanha sobre inscrições.

Método (simples, transparente e robusto para séries diárias com sazonalidade semanal):

1. Linha de base: para cada dia da campanha, o "esperado" é a média de inscrições do mesmo
   dia da semana nas N semanas anteriores ao início da campanha (padrão: 4 semanas).
2. Efeito: inscrições reais - esperadas, somadas no período (e % de aumento, "lift").
3. Teste placebo: o mesmo cálculo é repetido em centenas de janelas "comuns" do passado
   (sem campanha, mesmo tamanho). A significância é a fração dessas janelas que teve
   aumento igual ou maior que o observado. Se um aumento desses acontece em 30% das
   semanas comuns, não dá para atribuí-lo à campanha.
4. Grupo de comparação (quando o alvo é um recorte, ex. um curso): compara a PARTICIPAÇÃO
   do alvo no total da plataforma antes x durante. Isso desconta movimentos gerais
   (ex. início de semestre, feriados) que afetam todos os cursos.

Limitações: é uma análise observacional. Abertura de novas turmas, fim de prazo de
inscrição, outras campanhas simultâneas ou mudanças na plataforma também geram picos.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class ResultadoCampanha:
    """
    Resultado de :func:`analisar`.

    ``lift`` é a variação relativa (real/esperado - 1) e ``p_placebo`` a fração de janelas comuns com lift igual
    ou maior (``None`` se houver menos de 10 janelas). ``serie`` traz o diário para o gráfico, com a coluna
    ``periodo`` (antes, base, campanha, pós). ``share_*`` só existem quando se informa o total da plataforma.
    """
    serie: pd.DataFrame          # dia, inscricoes, esperado, periodo
    real: float
    esperado: float
    efeito: float
    lift: float                  # efeito / esperado
    p_placebo: float | None      # fração de janelas comuns com lift >= observado
    n_placebos: int
    lifts_placebo: np.ndarray
    real_pos: float | None
    esperado_pos: float | None
    share_antes: float | None
    share_durante: float | None


def _completar_dias(s: pd.Series, inicio, fim) -> pd.Series:
    idx = pd.date_range(inicio, fim, freq="D")
    return s.reindex(idx, fill_value=0).astype(float)


def _esperado(serie: pd.Series, base_ate: pd.Timestamp, dias: int, semanas_base: int,
              alvo_inicio: pd.Timestamp | None = None) -> np.ndarray | None:
    """
    Esperado por dia da semana: média de cada dia da semana nas `semanas_base` semanas antes de `base_ate`,
    aplicada aos `dias` a partir de `alvo_inicio` (por padrão, o próprio `base_ate`).
    """
    base = serie[(serie.index >= base_ate - pd.Timedelta(days=7 * semanas_base)) & (serie.index < base_ate)]
    if len(base) < 7 * semanas_base:
        return None
    media_dow = base.groupby(base.index.day_of_week).mean()
    dias_alvo = pd.date_range(alvo_inicio if alvo_inicio is not None else base_ate, periods=dias, freq="D")
    return media_dow.reindex(dias_alvo.day_of_week).to_numpy()


def analisar(
    diario: pd.Series,
    inicio,
    fim,
    semanas_base: int = 4,
    dias_pos: int = 14,
    total_plataforma: pd.Series | None = None,
    datas_excluir_placebo: list[tuple] | None = None,
    ultimo_dia=None,
) -> ResultadoCampanha:
    """
    diario: Series indexada por data com inscrições/dia do alvo.
    total_plataforma: Series com o total geral/dia (para o grupo de comparação).
    datas_excluir_placebo: outras campanhas (inicio, fim) a não usar como janelas "comuns".
    ultimo_dia: último dia com dados completos; dias posteriores nunca entram no cálculo nem no gráfico.
    """
    inicio, fim = pd.Timestamp(inicio), pd.Timestamp(fim)
    if fim < inicio:
        raise ValueError("Fim da campanha antes do início")
    primeiro = diario.index.min()
    ultimo_dado = diario.index.max()
    if ultimo_dia is not None:
        ultimo_dado = min(ultimo_dado, pd.Timestamp(ultimo_dia))
    if inicio > ultimo_dado:
        raise ValueError("A campanha começa depois do último dia com dados")
    fim_efetivo = min(fim, ultimo_dado)            # campanha em curso: mede só os dias já disponíveis
    dias = (fim_efetivo - inicio).days + 1
    serie = _completar_dias(diario[diario.index <= ultimo_dado], primeiro, ultimo_dado)

    esp = _esperado(serie, inicio, dias, semanas_base)
    if esp is None:
        raise ValueError(f"Histórico insuficiente: são necessárias {semanas_base} semanas antes do início")
    real_camp = serie[inicio:fim_efetivo].to_numpy()
    real, esperado = real_camp.sum(), esp.sum()
    efeito = real - esperado
    lift = efeito / esperado if esperado > 0 else np.nan

    # Pós-campanha (efeito residual ou "canibalização" de inscrições futuras)
    real_pos = esperado_pos = None
    if dias_pos > 0 and fim < ultimo_dado:
        ini_pos = fim + pd.Timedelta(days=1)
        fim_pos = min(fim + pd.Timedelta(days=dias_pos), ultimo_dado)
        n_pos = (fim_pos - ini_pos).days + 1
        e_pos = _esperado(serie, inicio, n_pos, semanas_base, alvo_inicio=ini_pos)  # mesma base pré-campanha
        if e_pos is not None and n_pos > 0:
            real_pos, esperado_pos = serie[ini_pos:fim_pos].sum(), e_pos.sum()

    # Placebos: janelas do mesmo tamanho, nos ~2 anos anteriores, que não se sobrepõem a campanhas
    bloqueios = [(inicio - pd.Timedelta(days=7), fim + pd.Timedelta(days=dias_pos))]
    for a, b in datas_excluir_placebo or []:
        bloqueios.append((pd.Timestamp(a) - pd.Timedelta(days=7 * semanas_base), pd.Timestamp(b)))
    lifts = []
    candidato = inicio - pd.Timedelta(days=dias + 7)
    limite = max(primeiro + pd.Timedelta(days=7 * semanas_base), inicio - pd.Timedelta(days=730))
    while candidato >= limite:
        c_fim = candidato + pd.Timedelta(days=dias - 1)
        if not any(candidato <= b and c_fim >= a for a, b in bloqueios):
            e = _esperado(serie, candidato, dias, semanas_base)
            if e is not None and e.sum() > 0:
                lifts.append(serie[candidato:c_fim].sum() / e.sum() - 1)
        candidato -= pd.Timedelta(days=7)   # passo semanal preserva o alinhamento de dia da semana
    lifts = np.array(lifts)
    p = float((lifts >= lift).mean()) if len(lifts) >= 10 and not np.isnan(lift) else None

    # Participação no total da plataforma (antes x durante)
    share_antes = share_durante = None
    if total_plataforma is not None:
        tot = _completar_dias(total_plataforma, primeiro, serie.index.max())
        ini_base = inicio - pd.Timedelta(days=7 * semanas_base)
        t_antes = tot[ini_base:inicio - pd.Timedelta(days=1)].sum()
        t_dur = tot[inicio:fim].sum()
        if t_antes > 0 and t_dur > 0:
            share_antes = serie[ini_base:inicio - pd.Timedelta(days=1)].sum() / t_antes
            share_durante = real / t_dur

    # Série para gráfico: 8 semanas antes até o pós-campanha
    ini_graf = inicio - pd.Timedelta(days=7 * max(semanas_base, 8))
    fim_graf = min(fim + pd.Timedelta(days=dias_pos), ultimo_dado)
    graf = serie[ini_graf:fim_graf].rename("inscricoes").to_frame()
    graf["esperado"] = np.nan
    e_full = _esperado(serie, inicio, (fim_graf - inicio).days + 1, semanas_base)
    graf.loc[inicio:fim_graf, "esperado"] = e_full
    graf["periodo"] = np.select(
        [graf.index < inicio - pd.Timedelta(days=7 * semanas_base), graf.index < inicio, graf.index <= fim],
        ["antes", "base", "campanha"], "pós")
    graf.index.name = "dia"

    return ResultadoCampanha(
        serie=graf.reset_index(), real=real, esperado=esperado, efeito=efeito, lift=lift,
        p_placebo=p, n_placebos=len(lifts), lifts_placebo=lifts,
        real_pos=real_pos, esperado_pos=esperado_pos,
        share_antes=share_antes, share_durante=share_durante,
    )


def interpretar(r: ResultadoCampanha) -> str:
    """Resumo em linguagem simples."""
    if np.isnan(r.lift):
        return "Não há inscrições na linha de base para comparar."
    direcao = "acima" if r.efeito >= 0 else "abaixo"
    txt = (f"Durante a campanha houve {r.real:,.0f} inscrições, {abs(r.lift):.0%} {direcao} do esperado "
           f"({r.esperado:,.0f}) — diferença de {r.efeito:+,.0f}.").replace(",", ".")
    if r.p_placebo is None:
        txt += " Histórico insuficiente para o teste placebo."
    elif r.p_placebo <= 0.05:
        qtd = "Nenhuma" if r.p_placebo == 0 else f"Só {r.p_placebo:.0%}"
        txt += (f" {qtd} das {r.n_placebos} janelas comuns do passado teve aumento igual ou maior: "
                "**é improvável que seja variação normal.**")
    elif r.p_placebo <= 0.15:
        txt += (f" {r.p_placebo:.0%} das {r.n_placebos} janelas comuns tiveram aumento igual ou maior: "
                "**indício fraco** de efeito.")
    else:
        txt += (f" {r.p_placebo:.0%} das {r.n_placebos} janelas comuns tiveram aumento igual ou maior: "
                "**não dá para distinguir de variação normal.**")
    if r.share_antes is not None and r.share_durante is not None and r.share_antes > 0:
        var = r.share_durante / r.share_antes - 1
        txt += (f" A participação do recorte no total da plataforma foi de {r.share_antes:.2%} para "
                f"{r.share_durante:.2%} ({var:+.0%}).")
    return txt
