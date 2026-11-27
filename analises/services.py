"""Regras do sistema: consulta às fontes, cruzamento dos resultados e geração do relatório em PDF."""
import io
import json
from dataclasses import dataclass
from decimal import Decimal

from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone
from shapely.geometry import shape
from shapely.validation import make_valid
from xml.sax.saxutils import escape

from imoveis.geo import area_ha
from imoveis.models import Imovel

from .models import Analise, FonteDeDados, Relatorio, ResultadoFonte

LIMITE_AREA_HA = 0.0001  # ignora sobreposições insignificantes (arestas encostadas)


class FonteIndisponivel(Exception):
    """A camada da fonte não pôde ser lida."""


class AnaliseNaoRegistrada(Exception):
    """Nenhuma fonte respondeu; nada foi registrado."""


@dataclass
class ResultadoTemporario:
    fonte: FonteDeDados
    situacao: str
    detalhe: str


def _rotulo(propriedades):
    for chave in ('nome', 'name', 'descricao', 'processo', 'codigo', 'cod_imovel'):
        if propriedades.get(chave):
            return str(propriedades[chave])
    return 'Feição sem nome'


def consultar_fonte(fonte, geom_imovel):
    """Cruza a geometria do imóvel com a camada GeoJSON importada da fonte."""
    S = ResultadoFonte.Situacao
    if not fonte.camada_geojson:
        aviso = 'Nenhuma camada foi importada para esta fonte.'
        if fonte.url_consulta:
            aviso += f' Consulte diretamente o portal do órgão: {fonte.url_consulta}'
        return ResultadoTemporario(fonte, S.NAO_VERIFICADO, aviso)
    try:
        with fonte.camada_geojson.open('rb') as arquivo:
            dados = json.load(arquivo)
        features = dados['features'] if dados.get('type') == 'FeatureCollection' else [dados]
    except Exception as erro:
        raise FonteIndisponivel(f'Não foi possível ler a camada da fonte {fonte.nome}.') from erro

    total_imovel = area_ha(geom_imovel) or 1
    achados = []
    for feature in features:
        try:
            geom = make_valid(shape(feature['geometry']))
            if not geom.intersects(geom_imovel):
                continue
            ha = area_ha(geom.intersection(geom_imovel))
        except Exception:
            continue
        if ha > LIMITE_AREA_HA:
            achados.append((_rotulo(feature.get('properties') or {}), ha))
    if not achados:
        return ResultadoTemporario(fonte, S.SEM_OCORRENCIA, 'Nenhuma feição desta camada se sobrepõe ao imóvel.')
    achados.sort(key=lambda x: -x[1])
    linhas = [f'{nome}: {ha:.2f} ha sobrepostos ({ha / total_imovel * 100:.1f}% do imóvel)' for nome, ha in achados[:10]]
    if len(achados) > 10:
        linhas.append(f'... e mais {len(achados) - 10} feição(ões).')
    return ResultadoTemporario(fonte, S.SOBREPOSICAO, '\n'.join(linhas))


def sobreposicao_com_outros_imoveis(imovel, geom_imovel):
    """Extensão 5a do caso de uso: sobreposição com outros imóveis cadastrados no sistema."""
    linhas = []
    for outro in Imovel.objects.exclude(pk=imovel.pk).exclude(geometria=''):
        geom = outro.geometria_shapely()
        if geom is None or not geom.intersects(geom_imovel):
            continue
        ha = area_ha(geom.intersection(geom_imovel))
        if ha > LIMITE_AREA_HA:
            linhas.append(f'Sobreposição com o imóvel cadastrado "{outro.nome}" (mat. {outro.matricula}): {ha:.2f} ha.')
    return linhas


def montar_observacoes(resultados, linhas_outros):
    S = ResultadoFonte.Situacao
    cont = {s: sum(1 for r in resultados if r.situacao == s) for s in S.values}
    texto = [f'{len(resultados)} fonte(s) selecionada(s): {cont[S.SOBREPOSICAO]} com sobreposição, '
             f'{cont[S.SEM_OCORRENCIA]} sem sobreposição, {cont[S.NAO_VERIFICADO]} não verificada(s) '
             f'e {cont[S.INDISPONIVEL]} indisponível(is).']
    texto += linhas_outros
    return '\n'.join(texto)


def executar_analise(imovel, usuario, fontes):
    """Caso de uso 2. Consulta as fontes, cruza os resultados e registra a análise (RN-05).

    Se nenhuma fonte responder, nada é registrado e AnaliseNaoRegistrada é levantada.
    Retorna (analise, lista_de_fontes_indisponiveis).
    """
    S = ResultadoFonte.Situacao
    geom = imovel.geometria_shapely()
    resultados, indisponiveis = [], []
    for fonte in fontes:
        if geom is None:
            resultados.append(ResultadoTemporario(
                fonte, S.NAO_VERIFICADO, 'O imóvel não possui limites (GeoJSON) cadastrados; cruzamento espacial não realizado.'))
            continue
        try:
            resultados.append(consultar_fonte(fonte, geom))
        except FonteIndisponivel as erro:
            indisponiveis.append(fonte)
            resultados.append(ResultadoTemporario(fonte, S.INDISPONIVEL, str(erro)))

    if all(r.situacao == S.INDISPONIVEL for r in resultados):
        raise AnaliseNaoRegistrada('Nenhuma das fontes selecionadas respondeu. A análise não foi registrada.')

    linhas_outros = sobreposicao_com_outros_imoveis(imovel, geom) if geom is not None else []
    with transaction.atomic():
        analise = Analise.objects.create(imovel=imovel, usuario=usuario,
                                         observacoes=montar_observacoes(resultados, linhas_outros))
        ResultadoFonte.objects.bulk_create([
            ResultadoFonte(analise=analise, fonte=r.fonte, situacao=r.situacao, detalhe=r.detalhe) for r in resultados])
    return analise, indisponiveis


# ---------------------------------------------------------------- relatório em PDF
def _pdf_bytes(analise):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    estilos = getSampleStyleSheet()
    normal = ParagraphStyle('n', parent=estilos['Normal'], fontSize=10, leading=13)
    pequeno = ParagraphStyle('p', parent=normal, fontSize=9, leading=11)
    titulo = ParagraphStyle('t', parent=estilos['Title'], fontSize=18)
    h2 = ParagraphStyle('h2', parent=estilos['Heading2'], fontSize=12, spaceBefore=10, spaceAfter=4)

    def P(texto, estilo=normal):
        return Paragraph(escape(str(texto)).replace('\n', '<br/>'), estilo)

    imovel, cliente = analise.imovel, analise.imovel.cliente
    analista = (analise.usuario.get_full_name() or analise.usuario.get_username()) if analise.usuario else '-'
    data = timezone.localtime(analise.data_hora).strftime('%d/%m/%Y %H:%M')

    def tabela_dados(linhas):
        t = Table([[P(k, pequeno), P(v)] for k, v in linhas], colWidths=[4.2 * cm, 12.8 * cm])
        t.setStyle(TableStyle([('GRID', (0, 0), (-1, -1), 0.4, colors.grey),
                               ('BACKGROUND', (0, 0), (0, -1), colors.whitesmoke),
                               ('VALIGN', (0, 0), (-1, -1), 'TOP')]))
        return t

    elementos = [P('Relatório de Análise de Imóvel', titulo), P(f'Análise nº {analise.pk} - {data}'), Spacer(1, 6)]
    elementos += [P('Cliente', h2), tabela_dados([('Nome', cliente.nome), ('CPF/CNPJ', cliente.cpf_cnpj_formatado),
                                                 ('Telefone', cliente.telefone or '-'), ('E-mail', cliente.email or '-')])]
    elementos += [P('Imóvel', h2), tabela_dados([
        ('Nome', imovel.nome), ('Matrícula', imovel.matricula), ('Município/UF', f'{imovel.municipio}/{imovel.uf}'),
        ('Área', f'{Decimal(str(imovel.area_ha)):.4f} ha'), ('Número do CAR', imovel.numero_car or '-'),
        ('Código SIGEF', imovel.codigo_sigef or '-')])]
    elementos += [P('Análise', h2), tabela_dados([('Data e hora', data), ('Analista', analista),
                                                 ('Situação', analise.get_status_display())])]

    linhas = [[P('Fonte', pequeno), P('Situação', pequeno), P('Detalhe', pequeno)]]
    for r in analise.resultados.select_related('fonte'):
        linhas.append([P(r.fonte.nome, pequeno), P(r.get_situacao_display(), pequeno), P(r.detalhe or '-', pequeno)])
    t = Table(linhas, colWidths=[3.2 * cm, 4 * cm, 9.8 * cm], repeatRows=1)
    t.setStyle(TableStyle([('GRID', (0, 0), (-1, -1), 0.4, colors.grey), ('BACKGROUND', (0, 0), (-1, 0), colors.lightgrey),
                           ('VALIGN', (0, 0), (-1, -1), 'TOP')]))
    elementos += [P('Resultado por fonte consultada', h2), t]
    if analise.observacoes:
        elementos += [P('Observações do cruzamento', h2), P(analise.observacoes)]
    elementos += [Spacer(1, 12), P('Documento gerado pelo sistema GeoAnálise. Os resultados dependem das camadas '
                                   'públicas importadas e não substituem a consulta oficial nos órgãos.', pequeno)]

    buffer = io.BytesIO()
    SimpleDocTemplate(buffer, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm, bottomMargin=2 * cm,
                      title=f'Relatório da análise {analise.pk}').build(elementos)
    return buffer.getvalue()


def gerar_relatorio(analise):
    """Caso de uso 3. RN-06: só gera relatório de análise concluída. Substitui o relatório anterior, se houver."""
    if analise.status != Analise.Status.CONCLUIDA:
        raise ValueError('O relatório só pode ser gerado a partir de uma análise concluída.')
    conteudo = _pdf_bytes(analise)
    relatorio, _ = Relatorio.objects.get_or_create(analise=analise)
    if relatorio.arquivo_pdf:
        relatorio.arquivo_pdf.delete(save=False)  # substitui o arquivo anterior
    relatorio.arquivo_pdf.save(f'relatorio_analise_{analise.pk}.pdf', ContentFile(conteudo), save=False)
    relatorio.resumo = analise.observacoes.split('\n')[0] if analise.observacoes else ''
    relatorio.save()
    return relatorio
