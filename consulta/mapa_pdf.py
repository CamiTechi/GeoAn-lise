"""Gera o mapa do imóvel em PDF (desenho vetorial: imóvel + camadas das bases próximas)."""
import io
import math

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas

from imoveis.geo import area_ha


def _aneis(geom):
    partes = geom.geoms if geom.geom_type == 'MultiPolygon' else [geom]
    for p in partes:
        if p.geom_type == 'Polygon':
            yield [list(p.exterior.coords)] + [list(i.coords) for i in p.interiors]


def _barra_nice(metros):
    base = 10 ** math.floor(math.log10(metros))
    for m in (1, 2, 5, 10):
        if m * base >= metros * 0.6:
            return m * base
    return 10 * base


def gerar_mapa_pdf(imovel, geom, camadas):
    largura, altura = landscape(A4)
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=landscape(A4))
    c.setTitle(f'Mapa do imóvel {imovel.nome}')

    # --- moldura do mapa
    mx, my, mw, mh = 30, 52, 560, 440
    # área mostrada: imóvel com uma folga em volta
    minx, miny, maxx, maxy = geom.bounds
    folga = max(maxx - minx, maxy - miny) * 0.35 or 0.002
    minx, miny, maxx, maxy = minx - folga, miny - folga, maxx + folga, maxy + folga
    kx = math.cos(math.radians((miny + maxy) / 2))
    dx, dy = (maxx - minx) * kx, (maxy - miny)
    esc = min(mw / dx, mh / dy)                       # pontos por grau de latitude
    ox, oy = mx + (mw - dx * esc) / 2, my + (mh - dy * esc) / 2

    def pt(lon, lat):
        return ox + (lon - minx) * kx * esc, oy + (lat - miny) * esc

    def desenhar(geometria, cor_traco, cor_fill, alpha, espessura, tracejado=None):
        c.saveState()
        c.setStrokeColor(cor_traco); c.setFillColor(cor_fill); c.setLineWidth(espessura)
        c.setFillAlpha(alpha)
        if tracejado:
            c.setDash(*tracejado)
        for aneis in _aneis(geometria):
            path = c.beginPath()
            for anel in aneis:
                for i, (x, y) in enumerate(anel):
                    px, py = pt(x, y)
                    path.moveTo(px, py) if i == 0 else path.lineTo(px, py)
                path.close()
            c.drawPath(path, stroke=1, fill=1, fillMode=0)
        c.restoreState()

    c.setFillColor(colors.HexColor('#e9efec')); c.rect(mx, my, mw, mh, stroke=0, fill=1)
    c.saveState()
    clip = c.beginPath(); clip.rect(mx, my, mw, mh); c.clipPath(clip, stroke=0, fill=0)
    # grade de referência
    c.setStrokeColor(colors.HexColor('#cbd6d0')); c.setLineWidth(0.4)
    for i in range(1, 8):
        c.line(mx + mw * i / 8, my, mx + mw * i / 8, my + mh)
        c.line(mx, my + mh * i / 8, mx + mw, my + mh * i / 8)
    for item in camadas:
        cor = colors.HexColor(item['cor'])
        for _, g, sobrepoe in item['feicoes']:
            desenhar(g, cor, cor, 0.45 if sobrepoe else 0.2, 1.4 if sobrepoe else 0.8)
    desenhar(geom, colors.black, colors.HexColor('#ffd400'), 0.25, 2.4)
    c.restoreState()
    c.setStrokeColor(colors.black); c.setLineWidth(1); c.rect(mx, my, mw, mh, stroke=1, fill=0)

    # --- cantos com coordenadas, escala e norte
    c.setFont('Helvetica', 7); c.setFillColor(colors.HexColor('#333333'))
    c.drawString(mx, my - 10, f'{miny:.4f}°, {minx:.4f}°')
    c.drawRightString(mx + mw, my + mh + 4, f'{maxy:.4f}°, {maxx:.4f}°')
    metros_por_pt = 111_320 / esc
    barra = _barra_nice(metros_por_pt * 90)
    comp = barra / metros_por_pt
    bx, by = mx + 12, my + 14
    c.setFillColor(colors.white); c.rect(bx - 6, by - 8, comp + 62, 26, stroke=0, fill=1)
    c.setFillColor(colors.black); c.setLineWidth(2); c.line(bx, by, bx + comp, by)
    c.setFont('Helvetica', 8)
    c.drawString(bx, by + 5, f'{barra / 1000:g} km' if barra >= 1000 else f'{barra:g} m')
    nx, ny = mx + mw - 24, my + mh - 52
    c.setFillColor(colors.white); c.rect(nx - 14, ny - 6, 28, 48, stroke=0, fill=1)
    c.setFillColor(colors.black)
    seta = c.beginPath(); seta.moveTo(nx, ny + 34); seta.lineTo(nx - 8, ny + 6); seta.lineTo(nx + 8, ny + 6); seta.close()
    c.drawPath(seta, stroke=0, fill=1)
    c.setFont('Helvetica-Bold', 10); c.drawCentredString(nx, ny - 4, 'N')

    # --- cabeçalho
    c.setFillColor(colors.HexColor('#14523b')); c.setFont('Helvetica-Bold', 17)
    c.drawString(mx, altura - 38, f'Mapa do imóvel: {imovel.nome}')
    c.setFillColor(colors.HexColor('#333333')); c.setFont('Helvetica', 9)
    c.drawString(mx, altura - 52, f'Cliente: {imovel.cliente.nome}   ·   Matrícula: {imovel.matricula}   ·   '
                                 f'{imovel.municipio}/{imovel.uf}   ·   Área: {imovel.area_ha} ha')

    # --- legenda
    lx, ly = 612, altura - 100
    c.setFillColor(colors.black); c.setFont('Helvetica-Bold', 10); c.drawString(lx, ly, 'Legenda'); ly -= 20
    c.setFont('Helvetica', 9)

    def linha(cor, texto, sub=None):
        nonlocal ly
        c.setFillColor(colors.HexColor(cor)); c.setStrokeColor(colors.black); c.setLineWidth(0.6)
        c.rect(lx, ly - 2, 12, 9, stroke=1, fill=1)
        c.setFillColor(colors.black); c.drawString(lx + 18, ly, texto)
        ly -= 12
        if sub:
            c.setFont('Helvetica', 7.5); c.setFillColor(colors.HexColor('#555555')); c.drawString(lx + 18, ly, sub)
            c.setFont('Helvetica', 9); ly -= 11
        ly -= 6

    linha('#ffd400', 'Imóvel', f'{area_ha(geom):.2f} ha (pelo desenho)')
    for item in camadas:
        total = len(item['feicoes']); sobrep = sum(1 for _, _, s in item['feicoes'] if s)
        sub = 'camada indisponível' if item['erro'] else f'{total} feição(ões) próxima(s), {sobrep} sobreposta(s)'
        linha(item['cor'], item['fonte'].nome, sub)
    c.setFont('Helvetica', 7.5); c.setFillColor(colors.HexColor('#555555'))
    for i, t in enumerate(['Feições mais escuras tocam o imóvel.', 'Sem imagem de fundo: desenho vetorial.',
                           'Coordenadas em graus (WGS 84).', f'Emitido em {timezone.localtime().strftime("%d/%m/%Y %H:%M")}.']):
        c.drawString(lx, 110 - i * 10, t)
    c.setFont('Helvetica', 7); c.drawString(mx, 22, 'Documento gerado pelo GeoAnálise a partir das camadas importadas. Não substitui a consulta oficial nos órgãos.')
    c.showPage(); c.save()
    return buf.getvalue()
