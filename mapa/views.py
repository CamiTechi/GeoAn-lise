import io
import json
from dataclasses import dataclass

from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404
from django.views import View
from django.views.generic import TemplateView
from shapely.geometry import mapping, shape
from shapely.validation import make_valid

from analises.models import FonteDeDados, ResultadoFonte
from analises.services import FonteIndisponivel, LIMITE_AREA_HA, consultar_fonte
from imoveis.geo import area_ha
from imoveis.models import Imovel

from . import fichas, shp

CORES = ['#e03131', '#1c7ed6', '#f08c00', '#ae3ec9', '#2f9e44', '#d6336c', '#0c8599']
S = ResultadoFonte.Situacao


@dataclass
class Linha:
    fonte: FonteDeDados
    situacao: str
    situacao_label: str
    detalhe: str


def ler_features(fonte):
    """Lê as feições da camada GeoJSON importada da fonte."""
    if not fonte.camada_geojson:
        raise FonteIndisponivel(f'A fonte {fonte.nome} não tem camada importada.')
    try:
        with fonte.camada_geojson.open('rb') as arquivo:
            dados = json.load(arquivo)
        return dados['features'] if dados.get('type') == 'FeatureCollection' else [dados]
    except Exception as erro:
        raise FonteIndisponivel(f'Não foi possível ler a camada da fonte {fonte.nome}.') from erro


def cruzar_com_fontes(imovel):
    """Situação do imóvel em cada base ativa (cálculo na hora; nada é gravado)."""
    geom = imovel.geometria_shapely()
    linhas = []
    for fonte in FonteDeDados.objects.filter(ativa=True):
        if geom is None:
            situacao, detalhe = S.NAO_VERIFICADO, 'O imóvel não possui limites (GeoJSON) cadastrados.'
        else:
            try:
                r = consultar_fonte(fonte, geom)
                situacao, detalhe = r.situacao, r.detalhe
            except FonteIndisponivel as erro:
                situacao, detalhe = S.INDISPONIVEL, str(erro)
        linhas.append(Linha(fonte, situacao, S(situacao).label, detalhe))
    return linhas


def pegar_feicao(fonte, indice):
    feicoes = ler_features(fonte)
    if not 0 <= indice < len(feicoes) or not feicoes[indice].get('geometry'):
        raise Http404('Feição não encontrada.')
    feicao = feicoes[indice]
    return dict(feicao.get('properties') or {}), make_valid(shape(feicao['geometry']))


def atributos_imovel(im):
    return {'id': im.pk, 'nome': im.nome, 'matricula': im.matricula, 'cliente': im.cliente.nome,
            'municipio': im.municipio, 'uf': im.uf, 'area_ha': str(im.area_ha), 'car': im.numero_car, 'sigef': im.codigo_sigef}


def baixar(conteudo, nome, tipo):
    return FileResponse(io.BytesIO(conteudo), as_attachment=True, filename=nome, content_type=tipo)


def fontes_com_cor():
    """Fontes ativas que têm camada importada, cada uma com a sua cor no mapa."""
    fontes = [f for f in FonteDeDados.objects.filter(ativa=True) if f.camada_geojson]
    return [(f, CORES[i % len(CORES)]) for i, f in enumerate(fontes)]


class MapaView(LoginRequiredMixin, TemplateView):
    template_name = 'mapa/mapa.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['config'] = {
            'fontes': [{'id': f.pk, 'nome': f.nome, 'orgao': f.orgao, 'cor': cor} for f, cor in fontes_com_cor()],
            'imovelInicial': self.request.GET.get('imovel'),
        }
        return ctx


class ImoveisGeoJSON(LoginRequiredMixin, View):
    def get(self, request):
        feicoes = []
        for im in Imovel.objects.select_related('cliente').exclude(geometria=''):
            geom = im.geometria_shapely()
            if geom is not None:
                feicoes.append({'type': 'Feature', 'geometry': mapping(geom), 'properties': atributos_imovel(im)})
        return JsonResponse({'type': 'FeatureCollection', 'features': feicoes})


class FonteGeoJSON(LoginRequiredMixin, View):
    def get(self, request, pk):
        fonte = get_object_or_404(FonteDeDados, pk=pk, ativa=True)
        try:
            feicoes = ler_features(fonte)
        except FonteIndisponivel as erro:  # RNF003: informa qual fonte falhou
            return JsonResponse({'erro': str(erro)}, status=502)
        saida = []
        for i, f in enumerate(feicoes):
            if f.get('geometry'):
                props = dict(f.get('properties') or {})
                props['_id'] = i  # posição da feição na camada (usada nos downloads)
                saida.append({'type': 'Feature', 'geometry': f['geometry'], 'properties': props})
        return JsonResponse({'type': 'FeatureCollection', 'features': saida})


class ImovelResumo(LoginRequiredMixin, View):
    def get(self, request, pk):
        im = get_object_or_404(Imovel.objects.select_related('cliente'), pk=pk)
        dados = atributos_imovel(im)
        dados['bases'] = [{'fonte_id': l.fonte.pk, 'fonte': l.fonte.nome, 'orgao': l.fonte.orgao, 'situacao': l.situacao,
                           'situacao_label': l.situacao_label, 'detalhe': l.detalhe} for l in cruzar_com_fontes(im)]
        return JsonResponse(dados)


class ImovelPDF(LoginRequiredMixin, View):
    def get(self, request, pk):
        im = get_object_or_404(Imovel.objects.select_related('cliente'), pk=pk)
        return baixar(fichas.pdf_ficha_imovel(im, cruzar_com_fontes(im)), f'documentacao_imovel_{im.pk}.pdf', 'application/pdf')


class ImovelShapefile(LoginRequiredMixin, View):
    def get(self, request, pk):
        im = get_object_or_404(Imovel.objects.select_related('cliente'), pk=pk)
        geom = im.geometria_shapely()
        if geom is None:
            raise Http404('Imóvel sem limites cadastrados.')
        atributos = {k: v for k, v in atributos_imovel(im).items() if k != 'id'}
        return baixar(shp.gerar_zip(f'imovel_{im.pk}', [(geom, atributos)]), f'imovel_{im.pk}_shapefile.zip', 'application/zip')


class FeicaoPDF(LoginRequiredMixin, View):
    def get(self, request, pk, indice):
        fonte = get_object_or_404(FonteDeDados, pk=pk)
        try:
            props, geom = pegar_feicao(fonte, indice)
        except FonteIndisponivel as erro:
            raise Http404(str(erro))
        sobrepostos = []
        for im in Imovel.objects.exclude(geometria=''):
            g = im.geometria_shapely()
            if g is not None and g.intersects(geom):
                ha = area_ha(g.intersection(geom))
                if ha > LIMITE_AREA_HA:
                    sobrepostos.append((im, ha))
        return baixar(fichas.pdf_ficha_feicao(fonte, props, geom, sobrepostos), f'ficha_{fonte.pk}_{indice}.pdf', 'application/pdf')


class FeicaoShapefile(LoginRequiredMixin, View):
    def get(self, request, pk, indice):
        fonte = get_object_or_404(FonteDeDados, pk=pk)
        try:
            props, geom = pegar_feicao(fonte, indice)
        except FonteIndisponivel as erro:
            raise Http404(str(erro))
        atributos = {'base': fonte.nome, **{k: v for k, v in props.items() if not str(k).startswith('_')}}
        return baixar(shp.gerar_zip(f'feicao_{fonte.pk}_{indice}', [(geom, atributos)]), f'feicao_{fonte.pk}_{indice}_shapefile.zip', 'application/zip')
