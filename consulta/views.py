import mimetypes
import os

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View
from shapely.geometry import mapping

from imoveis.forms import DocumentoForm
from imoveis.models import Documento, Imovel
from mapa.views import atributos_imovel, baixar, cruzar_com_fontes

from . import mapa_pdf, servicos


def _imovel(pk):
    return get_object_or_404(Imovel.objects.select_related('cliente'), pk=pk)


class BuscaView(LoginRequiredMixin, View):
    """Pesquisa por nome do cliente, CPF/CNPJ, matrícula, CAR, SIGEF ou município."""

    def get(self, request):
        q = request.GET.get('q', '').strip()
        imoveis, clientes = servicos.buscar(q)
        return render(request, 'consulta/busca.html', {'q': q, 'imoveis': imoveis, 'clientes': clientes})


class DossieView(LoginRequiredMixin, View):
    """Ficha completa do imóvel: dados públicos, documentos, situação nas bases e mapa."""

    def get(self, request, pk, form=None):
        imovel = _imovel(pk)
        return render(request, 'consulta/dossie.html', {
            'imovel': imovel, 'cliente': imovel.cliente,
            'bases': cruzar_com_fontes(imovel),
            'documentos': imovel.documentos.select_related('enviado_por'),
            'analises': imovel.analises.select_related('usuario')[:5],
            'form': form or DocumentoForm(),
            'tem_limites': imovel.geometria_shapely() is not None,
        })


class DossieGeoJSON(LoginRequiredMixin, View):
    """Imóvel + feições das bases que ficam ao redor dele (para o mapa da ficha)."""

    def get(self, request, pk):
        imovel = _imovel(pk)
        geom = imovel.geometria_shapely()
        if geom is None:
            return JsonResponse({'imovel': None, 'camadas': []})
        camadas = []
        for item in servicos.camadas_proximas(imovel, geom):
            camadas.append({
                'id': item['fonte'].pk, 'nome': item['fonte'].nome, 'cor': item['cor'], 'erro': item['erro'],
                'features': [{'type': 'Feature', 'geometry': mapping(g), 'properties': {**props, '_sobrepoe': sobrepoe}}
                             for props, g, sobrepoe in item['feicoes']]})
        return JsonResponse({'imovel': {'type': 'Feature', 'geometry': mapping(geom), 'properties': atributos_imovel(imovel)},
                             'camadas': camadas})


class MapaPDFView(LoginRequiredMixin, View):
    """Botão "Gerar mapa": PDF com o desenho do imóvel e das bases ao redor."""

    def get(self, request, pk):
        imovel = _imovel(pk)
        geom = imovel.geometria_shapely()
        if geom is None:
            raise Http404('Imóvel sem limites cadastrados.')
        pdf = mapa_pdf.gerar_mapa_pdf(imovel, geom, servicos.camadas_proximas(imovel, geom))
        return baixar(pdf, f'mapa_imovel_{imovel.pk}.pdf', 'application/pdf')


class DocumentoNovoView(LoginRequiredMixin, View):
    def post(self, request, pk):
        imovel = _imovel(pk)
        form = DocumentoForm(request.POST, request.FILES)
        if form.is_valid():
            doc = form.save(commit=False)
            doc.imovel, doc.enviado_por = imovel, request.user
            doc.save()
            messages.success(request, 'Documento anexado ao imóvel.')
        else:
            erros = '; '.join(f'{campo}: {" ".join(e)}' for campo, e in form.errors.items())
            messages.error(request, f'Não foi possível anexar o documento. {erros}')
        return redirect('consulta_dossie', pk=imovel.pk)


class DocumentoArquivoView(LoginRequiredMixin, View):
    def get(self, request, pk):
        doc = get_object_or_404(Documento, pk=pk)
        if not doc.arquivo:
            raise Http404
        tipo = mimetypes.guess_type(doc.arquivo.name)[0] or 'application/octet-stream'
        return FileResponse(doc.arquivo.open('rb'), content_type=tipo, as_attachment=request.GET.get('baixar') == '1',
                            filename=os.path.basename(doc.arquivo.name))


class DocumentoExcluirView(LoginRequiredMixin, View):
    def post(self, request, pk):
        doc = get_object_or_404(Documento, pk=pk)
        imovel_pk = doc.imovel_id
        if not (request.user.is_staff or doc.enviado_por_id == request.user.pk):
            messages.error(request, 'Só quem anexou o documento ou um administrador pode excluí-lo.')
        else:
            doc.arquivo.delete(save=False)
            doc.delete()
            messages.success(request, 'Documento excluído.')
        return redirect('consulta_dossie', pk=imovel_pk)
