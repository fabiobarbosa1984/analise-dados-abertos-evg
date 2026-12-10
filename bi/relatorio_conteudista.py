"""
Relatório em PDF da contribuição de um parceiro conteudista, para enviar a ele: uma página A4 de resumo e, no fim,
a tabela com todos os cursos do parceiro (lançamento, concluintes, posição na Escola e nota).

Função pura: recebe os números já calculados pela página Parceiros Conteudistas (dicionário descrito em
:func:`pdf_conteudista`) e devolve os bytes do PDF. Tudo é desenhado em vetor com o ``reportlab`` (textos,
gráficos e o mapa por UF a partir da malha do IBGE), então o arquivo fica nítido na tela e na impressão e não
depende do navegador. Fontes padrão do PDF (Helvetica), para gerar igual em Windows e Linux.
"""
from __future__ import annotations

import datetime as dt
import math
import unicodedata
from io import BytesIO

import pandas as pd
from reportlab.lib.colors import Color, HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

# ----------------------------------------------------------------------------- identidade visual
TEAL = HexColor("#008F8A")
TEAL_CLARO = HexColor("#A9D8D5")
TEAL_FUNDO = HexColor("#EEF7F6")
LARANJA_ESCURO = HexColor("#C2541B")
TINTA = HexColor("#1F2A30")       # texto principal
TINTA_2 = HexColor("#56636B")     # texto secundário
TINTA_3 = HexColor("#8C969E")     # rodapé, eixos
LINHA = HexColor("#DDE3E6")       # fios e grades
SEM_DADO = HexColor("#EEF0F1")
RAMPA = (HexColor("#E3F2F1"), HexColor("#004F4C"))   # mapa: sequencial em um tom

W, H = A4
M = 40                       # margem lateral
LARG = W - 2 * M
FONTE, NEGRITO, ITALICO = "Helvetica", "Helvetica-Bold", "Helvetica-Oblique"
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
FONTE_DADOS = "Portal Em Números - Dados Abertos - https://emnumeros.escolavirtual.gov.br/"


# ----------------------------------------------------------------------------- formatação pt-BR
def _vazio(v) -> bool:
    return v is None or (isinstance(v, float) and math.isnan(v)) or pd.isna(v)


def fmt_n(v, casas: int = 0) -> str:
    """``fmt_n(1234.5, 1) == '1.234,5'``; vazio vira travessão."""
    if _vazio(v):
        return "—"
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_pct(v, casas: int = 0, sinal: bool = False) -> str:
    """``fmt_pct(0.123, 1) == '12,3%'``."""
    if _vazio(v):
        return "—"
    return (f"{v * 100:+.{casas}f}%" if sinal else f"{v * 100:.{casas}f}%").replace(".", ",")


def fmt_compacto(v) -> str:
    """``1,2 mi``, ``345 mil``; abaixo de 10 mil, o número inteiro."""
    if _vazio(v):
        return "—"
    if abs(v) >= 1e6:
        return fmt_n(v / 1e6, 1) + " mi"
    if abs(v) >= 1e4:
        return fmt_n(v / 1e3, 0) + " mil"
    return fmt_n(v)


def rotulo_mes(d) -> str:
    """``rotulo_mes(date(2026, 3, 1)) == 'mar/26'``."""
    d = pd.Timestamp(d)
    return f"{MESES[d.month - 1]}/{d:%y}"


def texto(s) -> str:
    """Texto seguro para as fontes padrão do PDF (WinAnsi): troca o que não existe nelas."""
    s = unicodedata.normalize("NFC", str(s))
    return s.encode("cp1252", errors="replace").decode("cp1252")


def escapar(s) -> str:
    """Texto para dentro de um ``Paragraph`` (marcação estilo XML)."""
    return texto(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def encurtar(s: str, largura: float, fonte: str = FONTE, tam: float = 8) -> str:
    """Corta o texto com reticências para caber em ``largura`` pontos."""
    s = texto(s)
    if stringWidth(s, fonte, tam) <= largura:
        return s
    while s and stringWidth(s + "…", fonte, tam) > largura:
        s = s[:-1]
    return s.rstrip(" -–,.") + "…"


def passo_eixo(maximo: float, marcas: int = 3) -> float:
    """Passo "redondo" (1, 2, 2,5 ou 5 × 10^k) para cerca de ``marcas`` linhas de grade."""
    if maximo <= 0:
        return 1.0
    bruto = maximo / marcas
    base = 10 ** math.floor(math.log10(bruto))
    for m in (1, 2, 2.5, 5, 10):
        if bruto <= m * base:
            return m * base
    return 10 * base


def cor_escala(v: float, minimo: float, maximo: float) -> Color:
    """Cor da rampa sequencial (clara → escura), com corte em ``maximo``."""
    t = 0.0 if maximo <= minimo else min(max((v - minimo) / (maximo - minimo), 0.0), 1.0)
    t = t ** 0.8
    a, b = RAMPA
    return Color(a.red + (b.red - a.red) * t, a.green + (b.green - a.green) * t, a.blue + (b.blue - a.blue) * t)


def frase_principal(d: dict) -> str:
    """Parágrafo de abertura (com negritos) a partir dos números do parceiro conteudista."""
    b = lambda s: f"<b>{s}</b>"  # noqa: E731
    partes = [f"No período, os seus cursos receberam {b(fmt_n(d['mat']) + ' matrículas')}"]
    if not _vazio(d.get("share")) and d.get("total_conteudistas", 0) > 1:
        partes[-1] += f" ({fmt_pct(d['share'], 1)} de todas as matrículas da Escola no recorte)"
    partes[-1] += f", alcançaram {b(fmt_n(d['pessoas']) + (' pessoa' if d['pessoas'] == 1 else ' pessoas'))}"
    if d.get("municipios"):
        partes[-1] += f" em {b(fmt_n(d['municipios']) + (' município' if d['municipios'] == 1 else ' municípios'))}"
    if d.get("conclusoes"):
        partes[-1] += f" e já somam {b(fmt_n(d['conclusoes']) + ' conclusões')}"
    frase = partes[0] + "."
    pos = d.get("pos")
    if pos and pos <= 10 and d.get("total_conteudistas", 0) >= 5:
        frase += (" Com isso, ocupa a " + b("1ª posição") if pos == 1 else f" Com isso, ocupa a {b(str(int(pos)) + 'ª posição')}")
        frase += f" entre os {fmt_n(d['total_conteudistas'])} parceiros conteudistas com matrículas no período."
    if not _vazio(d.get("yoy")) and d["yoy"] > 0:
        frase += f" A procura cresceu {b(fmt_pct(d['yoy'], 1))} em relação ao mesmo período do ano anterior."
    return frase


# ----------------------------------------------------------------------------- blocos de desenho
class _Pagina:
    """Atalhos sobre o canvas com coordenadas medidas a partir do TOPO da página."""

    def __init__(self, c: canvas.Canvas):
        self.c = c

    def txt(self, x, topo, s, tam=8, fonte=FONTE, cor=TINTA, alinha="left", espaco=0.0):
        c = self.c
        c.setFillColor(cor)
        c.setFont(fonte, tam)
        s = texto(s)
        if espaco:            # espaçamento entre letras isolado: não pode vazar para os textos seguintes
            largura = stringWidth(s, fonte, tam) + espaco * max(len(s) - 1, 0)
            x -= {"left": 0, "right": largura, "center": largura / 2}[alinha]
            c.saveState()
            obj = c.beginText()
            obj.setTextOrigin(x, H - topo)
            obj.setFont(fonte, tam)
            obj.setCharSpace(espaco)
            obj.textOut(s)
            c.drawText(obj)
            c.restoreState()
            return
        {"left": c.drawString, "right": c.drawRightString, "center": c.drawCentredString}[alinha](x, H - topo, s)

    def paragrafo(self, x, topo, largura, html, tam=10, entrelinha=14.5, cor=TINTA, fonte=FONTE) -> float:
        estilo = ParagraphStyle("p", fontName=fonte, fontSize=tam, leading=entrelinha, textColor=cor)
        p = Paragraph(html, estilo)
        _, alt = p.wrap(largura, H)
        p.drawOn(self.c, x, H - topo - alt)
        return alt

    def fio(self, x1, topo, x2, cor=LINHA, esp=0.6):
        self.c.setStrokeColor(cor)
        self.c.setLineWidth(esp)
        self.c.line(x1, H - topo, x2, H - topo)

    def ret(self, x, topo, w, h, cor, raio=0.0, borda=None):
        c = self.c
        c.setFillColor(cor)
        if borda:
            c.setStrokeColor(borda)
            c.setLineWidth(0.6)
        if raio:
            c.roundRect(x, H - topo - h, w, h, raio, stroke=1 if borda else 0, fill=1)
        else:
            c.rect(x, H - topo - h, w, h, stroke=1 if borda else 0, fill=1)

    def barra(self, x, base, w, h, cor, vertical=True):
        """Barra com a ponta de dados arredondada e a base reta (ancorada no eixo)."""
        if h <= 0 or w <= 0:
            return
        r = min(1.6, w / 2, h / 2)
        c = self.c
        c.setFillColor(cor)
        if vertical:       # base = topo da linha de base (coordenada a partir do topo)
            c.roundRect(x, H - base, w, h, r, stroke=0, fill=1)
            c.rect(x, H - base, w, min(h, r + 0.1), stroke=0, fill=1)
        else:              # base = x inicial; x = topo da barra
            c.roundRect(base, H - x - h, w, h, r, stroke=0, fill=1)
            c.rect(base, H - x - h, min(w, r + 0.1), h, stroke=0, fill=1)

    def titulo_secao(self, x, topo, titulo, detalhe=""):
        self.txt(x, topo, titulo, 9, NEGRITO, TINTA)
        if detalhe:
            self.txt(x + stringWidth(texto(titulo), NEGRITO, 9) + 6, topo, detalhe, 7.5, FONTE, TINTA_3)


def _cabecalho(p: _Pagina, d: dict) -> float:
    p.ret(0, 0, W, 5, TEAL)
    p.txt(M, 34, "ESCOLA VIRTUAL.GOV  ·  RELATÓRIO DE CONTRIBUIÇÃO DO PARCEIRO CONTEUDISTA", 7, NEGRITO, TEAL, espaco=0.8)
    tam = 21 if stringWidth(texto(d["nome"]), NEGRITO, 21) <= LARG * 1.9 else 16
    alt = p.paragrafo(M, 44, LARG, escapar(d["nome"]), tam=tam, entrelinha=tam * 1.15, fonte=NEGRITO)
    y = 44 + alt + 14
    p.txt(M, y, f"Período analisado: {d['periodo_txt']}", 9, FONTE, TINTA_2)
    p.fio(M, y + 10, W - M)
    return y + 10


def _cartoes(p: _Pagina, topo: float, d: dict) -> float:
    def delta(v, rotulo, taxa=False):
        if _vazio(v):
            return None, TINTA_3
        s = (f"{v * 100:+.1f} p.p.".replace(".", ",") if taxa else fmt_pct(v, 1, sinal=True)) + " " + rotulo
        return s, (TEAL if v >= 0 else LARANJA_ESCURO)

    tx, tx_plat = d.get("tx_conc"), d.get("tx_conc_plat")
    cartoes = [
        ("Matrículas", fmt_n(d["mat"]), *delta(d.get("yoy"), "vs mesmo período do ano anterior")),
        ("Pessoas alcançadas", fmt_n(d["pessoas"]),
         None if _vazio(d.get("pct_novos")) else f"para {fmt_pct(d['pct_novos'])} das matrículas, foi a 1ª vez na Escola",
         TINTA_2),
        ("Conclusões", fmt_n(d.get("conclusoes")),
         None if _vazio(tx) else f"taxa de conclusão de {fmt_pct(tx)}"
                                 + ("" if _vazio(tx_plat) else f" (Escola: {fmt_pct(tx_plat)})"), TINTA_2),
        ("Municípios alcançados", fmt_n(d.get("municipios")),
         f"{fmt_n(d.get('cursos'))} {'curso' if d.get('cursos') == 1 else 'cursos'} com matrículas no período", TINTA_2),
    ]
    gap, h = 10, 66
    w = (LARG - gap * (len(cartoes) - 1)) / len(cartoes)
    for i, (rot, valor, sub, cor_sub) in enumerate(cartoes):
        x = M + i * (w + gap)
        p.ret(x, topo, w, h, TEAL_FUNDO, raio=4)
        p.ret(x, topo, 2.2, h, TEAL)
        p.txt(x + 10, topo + 15, rot.upper(), 6.5, NEGRITO, TINTA_2, espaco=0.4)
        tam = 19 if stringWidth(valor, NEGRITO, 19) < w - 18 else 15
        p.txt(x + 10, topo + 38, valor, tam, NEGRITO, TINTA)
        if sub:
            p.paragrafo(x + 10, topo + 44, w - 16, escapar(sub), tam=6.5, entrelinha=8, cor=cor_sub)
    return topo + h


def _mensal(p: _Pagina, topo: float, d: dict, altura: float = 104) -> float:
    m = d.get("mensal")
    p.titulo_secao(M, topo, "Matrículas por mês", "últimos 24 meses fechados")
    # legenda
    xl = W - M
    for rot, cor in (("12 meses mais recentes", TEAL), ("12 meses anteriores", TEAL_CLARO))[::-1]:
        xl -= stringWidth(rot, FONTE, 7)
        p.txt(xl, topo, rot, 7, FONTE, TINTA_2)
        xl -= 10
        p.ret(xl, topo - 6.5, 7, 7, cor, raio=1.5)
        xl -= 12
    if m is None or len(m) == 0:
        p.txt(M, topo + 30, "Sem matrículas nos últimos 24 meses.", 8, ITALICO, TINTA_3)
        return topo + altura
    vals = m["n"].astype(float).tolist()
    meses = list(m["m"])
    rotulo_y = 30
    x0, x1 = M + rotulo_y, W - M
    base = topo + altura
    alto = altura - 30
    passo = passo_eixo(max(vals))
    teto = max(passo * math.ceil(max(vals) / passo), passo)
    # grade
    k = 0
    while k * passo <= teto + 1e-9:
        y = base - alto * (k * passo / teto)
        p.fio(x0, y, x1, LINHA if k else TINTA_3, 0.5 if k else 0.7)
        p.txt(x0 - 4, y + 2.3, fmt_compacto(k * passo), 6.5, FONTE, TINTA_3, "right")
        k += 1
    largura = (x1 - x0) / len(vals)
    i_max = max(range(len(vals)), key=lambda i: vals[i])
    destaque = {i_max, len(vals) - 1}
    for i, v in enumerate(vals):
        h = alto * v / teto
        x = x0 + i * largura + largura * 0.16
        recente = i >= len(vals) - 12
        p.barra(x, base, largura * 0.68, h, TEAL if recente else TEAL_CLARO)
        if i in destaque and v > 0:
            p.txt(x + largura * 0.34, base - h - 3, fmt_compacto(v), 6.5, NEGRITO, TINTA, "center")
        if i % 3 == 0 or i == len(vals) - 1:
            p.txt(x + largura * 0.34, base + 9, rotulo_mes(meses[i]), 6.5, FONTE, TINTA_3, "center")
    return base + 10


def _cursos(p: _Pagina, x: float, topo: float, larg: float, d: dict, n_max: int = 8) -> None:
    cc = d.get("cursos_tab")
    p.titulo_secao(x, topo, "Cursos mais procurados", "matrículas no período")
    if cc is None or cc.empty:
        p.txt(x, topo + 24, "Sem matrículas no período.", 8, ITALICO, TINTA_3)
        return
    top = cc.head(n_max)
    maximo = float(top.mat.max())
    larg_val = 42
    y = topo + 18
    for _, r in top.iterrows():
        p.txt(x, y + 6, encurtar(r.curso, larg - larg_val, FONTE, 7.5), 7.5, FONTE, TINTA)
        w = max((larg - larg_val) * float(r.mat) / maximo, 1.5)
        p.barra(y + 10, x, w, 5.5, TEAL, vertical=False)
        p.txt(x + larg, y + 15, fmt_n(r.mat), 7.5, NEGRITO, TINTA, "right")
        y += 23
    resto = cc.iloc[n_max:]
    if len(resto):
        fat = resto.mat.sum() / cc.mat.sum()
        p.txt(x, y + 6, f"e mais {fmt_n(len(resto))} {'curso' if len(resto) == 1 else 'cursos'} "
                        f"({fmt_pct(fat)} das matrículas)", 7, ITALICO, TINTA_3)


def _mercator(lon: float, lat: float) -> tuple[float, float]:
    return math.radians(lon), math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def _aneis(geom: dict):
    if geom["type"] == "Polygon":
        yield from geom["coordinates"]
    elif geom["type"] == "MultiPolygon":
        for pol in geom["coordinates"]:
            yield from pol


def _mapa(p: _Pagina, x: float, topo: float, larg: float, alt: float, d: dict) -> None:
    p.titulo_secao(x, topo, "Alcance por UF", "alunos por 100 mil habitantes")
    malha, uf = d.get("malha"), d.get("uf")
    if not malha or uf is None or uf.empty:
        p.txt(x, topo + 24, "Sem alunos com UF informada.", 8, ITALICO, TINTA_3)
        return
    valores = dict(zip(uf.cod_uf.astype(int), uf.alcance.astype(float), strict=True))
    serie = uf.alcance.dropna().sort_values(ascending=False)
    minimo = float(serie.min())
    teto = float(serie.iloc[1]) if len(serie) > 2 and serie.iloc[0] > 1.6 * serie.iloc[1] > 0 else float(serie.max())
    pts = [_mercator(*pt) for f in malha["features"] for anel in _aneis(f["geometry"]) for pt in anel]
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    caixa_alt = alt - 52
    esc = min(larg / (max(xs) - min(xs)), caixa_alt / (max(ys) - min(ys)))
    ox = x + (larg - esc * (max(xs) - min(xs))) / 2
    oy_topo = topo + 12
    c = p.c
    c.setStrokeColor(HexColor("#FFFFFF"))
    c.setLineWidth(0.6)
    c.setLineJoin(1)
    for f in malha["features"]:
        v = valores.get(int(f["properties"]["codarea"]))
        c.setFillColor(SEM_DADO if v is None or math.isnan(v) else cor_escala(v, minimo, teto))
        path = c.beginPath()
        for anel in _aneis(f["geometry"]):
            for j, (lon, lat) in enumerate(anel):
                mx, my = _mercator(lon, lat)
                px, py = ox + (mx - min(xs)) * esc, H - oy_topo - (max(ys) - my) * esc
                path.moveTo(px, py) if j == 0 else path.lineTo(px, py)
            path.close()
        c.drawPath(path, stroke=1, fill=1, fillMode=0)
    # legenda em gradiente
    ly = topo + alt - 30
    lw, lx = min(150, larg * 0.62), x + (larg - min(150, larg * 0.62)) / 2
    passos = 40
    for i in range(passos):
        p.ret(lx + lw * i / passos, ly, lw / passos + 0.3, 5, cor_escala(minimo + (teto - minimo) * i / (passos - 1),
                                                                            minimo, teto))
    p.txt(lx, ly + 13, fmt_n(minimo, 1), 6.5, FONTE, TINTA_3)
    p.txt(lx + lw, ly + 13, fmt_n(teto, 1) + ("+" if teto < serie.max() else ""), 6.5, FONTE, TINTA_3, "right")
    top3 = uf.sort_values("alcance", ascending=False).head(3)
    p.txt(x + larg / 2, ly + 25, "Maior alcance: " + "  ·  ".join(f"{r.uf} ({fmt_n(r.alcance, 1)})"
                                                                  for _, r in top3.iterrows()),
          7, FONTE, TINTA_2, "center")


def _perfil(p: _Pagina, x: float, topo: float, larg: float, d: dict) -> None:
    p.titulo_secao(x, topo, "Quem são os alunos", "% das matrículas")
    # legenda
    p.c.setFillColor(TEAL)
    p.c.circle(x + 3, H - topo - 11, 2.6, stroke=0, fill=1)
    p.txt(x + 9, topo + 13.5, "seus cursos", 6.5, FONTE, TINTA_2)
    xl = x + 9 + stringWidth("seus cursos", FONTE, 6.5) + 12
    p.c.setStrokeColor(TINTA_2)
    p.c.setLineWidth(1.2)
    p.c.line(xl, H - topo - 7.5, xl, H - topo - 14.5)
    p.txt(xl + 5, topo + 13.5, "média da Escola", 6.5, FONTE, TINTA_2)
    rot_w, val_w = 104, 30
    tx0, tx1 = x + rot_w, x + larg - val_w
    y = topo + 30
    linhas = d.get("perfil", [])
    # cabe até o rodapé: linhas mais juntas quando há muitos indicadores (ex.: 7 com os de servidores)
    passo = min(15.5, (H - 50 - y) / max(len(linhas) - 1, 1))
    for rotulo, v, ref in linhas:
        p.txt(x, y + 2.5, rotulo, 7.5, FONTE, TINTA)
        p.fio(tx0, y, tx1, LINHA, 2.2)
        if not _vazio(ref):
            xr = tx0 + (tx1 - tx0) * float(ref)
            p.c.setStrokeColor(TINTA_2)
            p.c.setLineWidth(1.2)
            p.c.line(xr, H - y + 4, xr, H - y - 4)
        if not _vazio(v):
            xv = tx0 + (tx1 - tx0) * float(v)
            p.c.setFillColor(TEAL)
            p.c.setStrokeColor(HexColor("#FFFFFF"))
            p.c.setLineWidth(1)
            p.c.circle(xv, H - y, 3.4, stroke=1, fill=1)
        p.txt(x + larg, y + 2.5, fmt_pct(v), 7.5, NEGRITO, TINTA, "right")
        y += passo


def _historico(p: _Pagina, x: float, topo: float, larg: float, alt: float, d: dict) -> None:
    hist = d.get("historico") or {}
    p.ret(x, topo, larg, alt, TEAL_FUNDO, raio=5)
    estreia = hist.get("estreia")
    titulo = "TRAJETÓRIA NA ESCOLA" + (f"  ·  DESDE {rotulo_mes(estreia).upper().replace('/', '/20')}"
                                       if estreia is not None and not _vazio(estreia) else "")
    p.txt(x + 12, topo + 17, titulo, 6.5, NEGRITO, TEAL, espaco=0.5)
    itens = [("matrículas", hist.get("mat")), ("pessoas", hist.get("pessoas")), ("conclusões", hist.get("conclusoes"))]
    w = (larg - 24) / 3
    for i, (rot, v) in enumerate(itens):
        xi = x + 12 + i * w
        p.txt(xi, topo + 40, fmt_compacto(v), 15, NEGRITO, TINTA)
        p.txt(xi, topo + 51, rot, 7, FONTE, TINTA_2)
    p.paragrafo(x + 12, topo + 60, larg - 24,
                "Obrigado pela parceria. Cada matrícula é um servidor público ou cidadão que escolheu "
                "aprender com os seus cursos.", tam=7.5, entrelinha=10, cor=TINTA_2, fonte=ITALICO)


def _rodape(p: _Pagina, d: dict) -> None:
    topo = H - 38
    p.fio(M, topo, W - M, LINHA, 0.5)
    gerado = d.get("gerado_em") or dt.datetime.now()
    linha1 = f"Gerado em {gerado:%d/%m/%Y} às {gerado:%H:%M}  ·  Filtros: {d.get('filtros_txt', '')}"
    ultimo = d.get("ultimo_dia")
    linha2 = f"Fonte: {FONTE_DADOS}" + (f"  ·  Dados até {ultimo:%d/%m/%Y}" if ultimo else "")
    p.txt(M, topo + 10, encurtar(linha1, LARG, FONTE, 6.3), 6.3, FONTE, TINTA_3)
    p.txt(M, topo + 19, encurtar(linha2, LARG, FONTE, 6.3), 6.3, FONTE, TINTA_3)


# ----------------------------------------------------------------------------- tabela de cursos (páginas finais)
#: colunas da tabela: (título, largura, alinhamento); a do curso ocupa o resto da largura
_COLS_CURSOS = [("Lançamento", 62, "left"), ("Concluintes", 62, "right"), ("Posição na Escola", 90, "right"),
                ("Nota", 40, "right")]
_LIMITE_TABELA = H - 66      # a última linha termina acima das notas e do rodapé


def _topo_cursos(p: _Pagina, d: dict, continuacao: bool) -> float:
    p.ret(0, 0, W, 5, TEAL)
    p.txt(M, 34, "ESCOLA VIRTUAL.GOV  ·  RELATÓRIO DE CONTRIBUIÇÃO DO PARCEIRO CONTEUDISTA", 7, NEGRITO, TEAL, espaco=0.8)
    p.txt(M, 54, encurtar(d["nome"], LARG, NEGRITO, 13), 13, NEGRITO, TINTA)
    titulo = "Cursos do parceiro conteudista" + (" (continuação)" if continuacao else "")
    p.titulo_secao(M, 78, titulo, "" if continuacao else f"concluintes e posição no período {d.get('periodo_txt', '')}")
    return 92


def _cabecalho_tabela(p: _Pagina, y: float, larg_curso: float, total: int | None) -> float:
    p.txt(M, y + 8, "CURSO", 6.5, NEGRITO, TINTA_2, espaco=0.4)
    x = M + larg_curso
    for titulo, larg, alinha in _COLS_CURSOS:
        rot = titulo.upper()
        p.txt(x + larg if alinha == "right" else x, y + 8, rot, 6.5, NEGRITO, TINTA_2, alinha, espaco=0.4)
        x += larg
    if total:
        p.txt(W - M - _COLS_CURSOS[-1][1], y + 16, f"entre {fmt_n(total)} cursos", 6, FONTE, TINTA_3, "right")
    y += 20 if total else 13
    p.fio(M, y, W - M, TINTA_3, 0.6)
    return y


def _notas_tabela(d: dict, tem_estimada: bool) -> str:
    total = d.get("total_cursos_escola")
    notas = ("<b>Concluintes:</b> pessoas que concluíram o curso, entre as matrículas feitas no período e nos filtros do "
             "relatório. <b>Posição na Escola:</b> lugar do curso entre "
             + (f"os {fmt_n(total)} cursos" if total else "os cursos") +
             " da Escola com matrícula no mesmo recorte, pelo número de concluintes (empates dividem a posição). "
             "<b>Nota:</b> média das avaliações dos alunos (1 a 5), do catálogo; — = sem avaliações.")
    if tem_estimada:
        notas += " <b>*</b> Sem data de lançamento no catálogo: data da 1ª matrícula no curso."
    omitidos = d.get("cursos_omitidos") or 0
    if omitidos:
        notas += (f" Não aparecem {fmt_n(omitidos)} {'curso antigo' if omitidos == 1 else 'cursos antigos'}, fora do "
                  "catálogo atual e sem matrícula no período.")
    return notas


def _paginas_cursos(c: canvas.Canvas, d: dict) -> None:
    """Tabela com todos os cursos do parceiro, em quantas páginas forem precisas (cabeçalho repetido)."""
    t = d.get("cursos_lista")
    if t is None or t.empty:
        return
    larg_curso = LARG - sum(larg for _, larg, _ in _COLS_CURSOS)
    estilo = ParagraphStyle("c", fontName=FONTE, fontSize=7.5, leading=9, textColor=TINTA)
    tem_estimada = bool((t.data_origem == "1ª matrícula").any())
    p = _Pagina(c)
    y = _cabecalho_tabela(p, _topo_cursos(p, d, False), larg_curso, d.get("total_cursos_escola"))
    for i, (_, r) in enumerate(t.iterrows()):
        par = Paragraph(escapar(r.curso), estilo)
        _, alt = par.wrap(larg_curso - 12, H)
        h = max(alt + 7, 15)
        if y + h > _LIMITE_TABELA:
            _rodape(p, d)
            c.showPage()
            p = _Pagina(c)
            y = _cabecalho_tabela(p, _topo_cursos(p, d, True), larg_curso, d.get("total_cursos_escola"))
        if i % 2 == 0:
            p.ret(M, y, LARG, h, TEAL_FUNDO)
        par.drawOn(c, M + 4, H - y - 3.5 - alt)
        meio = y + h / 2 + 2.6
        data = "—" if _vazio(r.data) else f"{pd.Timestamp(r.data):%d/%m/%Y}" + ("*" if r.data_origem == "1ª matrícula" else "")
        valores = [data, fmt_n(r.concluintes), "—" if _vazio(r.posicao) else f"{int(r.posicao)}º",
                   "—" if _vazio(r.nota) else fmt_n(r.nota, 2)]
        x = M + larg_curso
        for (_, larg, alinha), v in zip(_COLS_CURSOS, valores, strict=True):
            negrito = alinha == "right" and v != "—"
            p.txt(x + larg if alinha == "right" else x, meio, v, 7.5, NEGRITO if negrito else FONTE,
                  TINTA if v != "—" else TINTA_3, alinha)
            x += larg
        y += h
    p.fio(M, y, W - M, LINHA, 0.5)
    notas = _notas_tabela(d, tem_estimada)
    _, alt_notas = Paragraph(notas, ParagraphStyle("n", fontName=FONTE, fontSize=6.5, leading=8.4)).wrap(LARG, H)
    if y + 8 + alt_notas > H - 46:          # as notas não cabem acima do rodapé: vão para a página seguinte
        _rodape(p, d)
        c.showPage()
        p = _Pagina(c)
        y = _topo_cursos(p, d, True)
    p.paragrafo(M, y + 8, LARG, notas, tam=6.5, entrelinha=8.4, cor=TINTA_3)
    _rodape(p, d)
    c.showPage()


# ----------------------------------------------------------------------------- entrada
def nome_arquivo(nome: str, data) -> str:
    """``EVG_parceiro_conteudista_<nome-sem-acento>_<aaaa-mm-dd>.pdf``, seguro para qualquer sistema de arquivos."""
    base = unicodedata.normalize("NFKD", str(nome)).encode("ascii", "ignore").decode()
    base = "".join(ch if ch.isalnum() else "_" for ch in base)
    base = "_".join(filter(None, base.split("_")))[:60].strip("_") or "conteudista"
    return f"EVG_parceiro_conteudista_{base}_{pd.Timestamp(data):%Y-%m-%d}.pdf"


def pdf_conteudista(d: dict) -> bytes:
    """
    Gera o PDF: uma página de resumo e, se houver ``cursos_lista``, a tabela de cursos. Chaves de ``d`` (ausentes ou vazias viram "—"):

    nome, periodo_txt, filtros_txt, gerado_em (datetime), ultimo_dia (date);
    mat, share, pos, total_conteudistas, pessoas, pct_novos, conclusoes, tx_conc, tx_conc_plat, municipios,
    cursos, yoy; mensal (DataFrame ``m``, ``n``: 24 meses); cursos_tab (DataFrame ``curso``, ``mat``, em ordem);
    uf (DataFrame ``cod_uf``, ``uf``, ``alcance``) e malha (GeoJSON das UFs do IBGE);
    perfil (lista de ``(rótulo, fração do parceiro conteudista, fração da Escola)``);
    historico (dict ``estreia``, ``mat``, ``pessoas``, ``conclusoes``);
    cursos_lista (DataFrame de :func:`conteudista.lista_de_cursos`), total_cursos_escola e cursos_omitidos: tabela
    com os cursos do parceiro nas páginas seguintes (sem ela, o PDF tem uma página só).
    """
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4, pageCompression=1)
    c.setTitle(texto(f"Relatório de contribuição · {d['nome']}"))
    c.setAuthor("Escola Virtual.Gov (Enap)")
    c.setSubject(texto(f"Período: {d.get('periodo_txt', '')}"))
    p = _Pagina(c)

    y = _cabecalho(p, d)
    y += 14
    y += p.paragrafo(M, y, LARG, frase_principal(d), tam=10, entrelinha=14.5)
    y = _cartoes(p, y + 14, d)
    y = _mensal(p, y + 24, d)

    col = (LARG - 24) / 2
    y_cols = y + 26
    _cursos(p, M, y_cols, col, d)
    _mapa(p, M + col + 24, y_cols, col, 218, d)

    # espaço restante até o rodapé, dividido entre perfil e trajetória
    y_baixo = max(y_cols + 222, H - 158)
    _perfil(p, M, y_baixo, col, d)
    _historico(p, M + col + 24, y_baixo - 10, col, 96, d)
    _rodape(p, d)
    c.showPage()
    _paginas_cursos(c, d)
    c.save()
    return buf.getvalue()
