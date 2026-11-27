"""PDFs do mapa: ficha da propriedade (documentação) e ficha de uma feição de uma base."""
import io
from decimal import Decimal
from xml.sax.saxutils import escape

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from imoveis.geo import area_ha

_est = getSampleStyleSheet()
NORMAL = ParagraphStyle('n', parent=_est['Normal'], fontSize=10, leading=13)
PEQUENO = ParagraphStyle('p', parent=NORMAL, fontSize=9, leading=11)
TITULO = ParagraphStyle('t', parent=_est['Title'], fontSize=18)
H2 = ParagraphStyle('h2', parent=_est['Heading2'], fontSize=12, spaceBefore=10, spaceAfter=4)


def _p(texto, estilo=NORMAL):
    return Paragraph(escape(str(texto)).replace('\n', '<br/>'), estilo)


def _tabela_dados(linhas):
    t = Table([[_p(k, PEQUENO), _p(v)] for k, v in linhas], colWidths=[4.2 * cm, 12.8 * cm])
    t.setStyle(TableStyle([('GRID', (0, 0), (-1, -1), 0.4, colors.grey), ('BACKGROUND', (0, 0), (0, -1), colors.whitesmoke),
                           ('VALIGN', (0, 0), (-1, -1), 'TOP')]))
    return t


def _montar(titulo, subtitulo, elementos):
    buffer = io.BytesIO()
    rodape = _p('Documento gerado pelo sistema GeoAnálise. Os resultados dependem das camadas públicas importadas '
                'e não substituem a consulta oficial nos órgãos.', PEQUENO)
    SimpleDocTemplate(buffer, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm, bottomMargin=2 * cm,
                      title=titulo).build([_p(titulo, TITULO), _p(subtitulo), Spacer(1, 6), *elementos, Spacer(1, 12), rodape])
    return buffer.getvalue()


def pdf_ficha_imovel(imovel, resultados):
    """Documentação da propriedade: dados cadastrais + situação do imóvel em cada base."""
    c = imovel.cliente
    agora = timezone.localtime().strftime('%d/%m/%Y %H:%M')
    el = [_p('Cliente', H2), _tabela_dados([('Nome', c.nome), ('CPF/CNPJ', c.cpf_cnpj_formatado),
                                           ('Telefone', c.telefone or '-'), ('E-mail', c.email or '-')]),
          _p('Imóvel', H2), _tabela_dados([
              ('Nome', imovel.nome), ('Matrícula', imovel.matricula), ('Município/UF', f'{imovel.municipio}/{imovel.uf}'),
              ('Área', f'{Decimal(str(imovel.area_ha)):.4f} ha'), ('Número do CAR', imovel.numero_car or '-'),
              ('Código SIGEF', imovel.codigo_sigef or '-')])]
    linhas = [[_p('Base', PEQUENO), _p('Situação', PEQUENO), _p('Detalhe', PEQUENO)]]
    for r in resultados:
        linhas.append([_p(r.fonte.nome, PEQUENO), _p(r.situacao_label, PEQUENO), _p(r.detalhe or '-', PEQUENO)])
    t = Table(linhas, colWidths=[3.2 * cm, 4 * cm, 9.8 * cm], repeatRows=1)
    t.setStyle(TableStyle([('GRID', (0, 0), (-1, -1), 0.4, colors.grey), ('BACKGROUND', (0, 0), (-1, 0), colors.lightgrey),
                           ('VALIGN', (0, 0), (-1, -1), 'TOP')]))
    el += [_p('Situação do imóvel em cada base', H2), t]
    return _montar('Documentação da Propriedade', f'{imovel.nome} - emitido em {agora}', el)


def pdf_ficha_feicao(fonte, propriedades, geom, imoveis_sobrepostos):
    """Ficha de uma feição (polígono) de uma base: todos os atributos + imóveis cadastrados que a tocam."""
    agora = timezone.localtime().strftime('%d/%m/%Y %H:%M')
    linhas = [('Base', f'{fonte.nome} ({fonte.orgao})'), ('Área aproximada', f'{area_ha(geom):.2f} ha')]
    linhas += [(str(k), '' if v is None else str(v)) for k, v in propriedades.items() if not str(k).startswith('_')]
    el = [_p('Atributos da feição', H2), _tabela_dados(linhas)]
    if imoveis_sobrepostos:
        el += [_p('Imóveis cadastrados que se sobrepõem a esta feição', H2),
               _tabela_dados([(f'{im.nome} (mat. {im.matricula})', f'{ha:.2f} ha sobrepostos') for im, ha in imoveis_sobrepostos])]
    return _montar('Ficha da Feição', f'{fonte.nome} - emitido em {agora}', el)
