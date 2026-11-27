from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import ProtectedError, Q
from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from . import coordenadas
from .forms import ImovelForm
from .geo import pontos_svg
from .models import Imovel


class ImovelListView(LoginRequiredMixin, ListView):
    model = Imovel
    paginate_by = 10
    template_name = 'imoveis/imovel_list.html'

    def get_queryset(self):
        qs = super().get_queryset().select_related('cliente')
        q = self.request.GET.get('q', '').strip()
        if q:
            qs = qs.filter(Q(nome__icontains=q) | Q(matricula__icontains=q) | Q(municipio__icontains=q)
                           | Q(numero_car__icontains=q) | Q(cliente__nome__icontains=q))
        return qs


class ImovelDetailView(LoginRequiredMixin, DetailView):
    model = Imovel
    template_name = 'imoveis/imovel_detail.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        geom = self.object.geometria_shapely()
        ctx['svg_poligonos'] = pontos_svg(geom) if geom is not None else []
        ctx['analises'] = self.object.analises.select_related('usuario')[:10]
        return ctx


class LimitesContextMixin:
    template_name = 'imoveis/imovel_form.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        form = ctx['form']
        ctx['campos_gerais'] = [form[n] for n in ('cliente', 'nome', 'matricula', 'municipio', 'uf', 'numero_car', 'codigo_sigef', 'area_ha')]
        return ctx


class CoordenadaView(LoginRequiredMixin, View):
    """Converte uma coordenada digitada (decimal, graus-minutos-segundos ou UTM) para o mapa ir até ela."""

    def get(self, request):
        fuso = request.GET.get('sistema', '')
        try:
            pontos = coordenadas.parse_pontos(request.GET.get('q', ''), int(fuso) if fuso.isdigit() else None)
        except coordenadas.CoordenadaInvalida as erro:
            return JsonResponse({'erro': str(erro)}, status=400)
        if not pontos:
            return JsonResponse({'erro': 'Digite uma coordenada, por exemplo -15,2125 -55,4544.'}, status=400)
        return JsonResponse({'lon': pontos[0][0], 'lat': pontos[0][1]})


class ImovelCreateView(LimitesContextMixin, LoginRequiredMixin, CreateView):
    model = Imovel
    form_class = ImovelForm
    extra_context = {'titulo': 'Novo imóvel', 'voltar': reverse_lazy('imovel_list')}

    def get_initial(self):
        inicial = super().get_initial()
        if self.request.GET.get('cliente'):
            inicial['cliente'] = self.request.GET['cliente']
        return inicial

    def form_valid(self, form):
        messages.success(self.request, 'Imóvel cadastrado com sucesso.')
        return super().form_valid(form)


class ImovelUpdateView(LimitesContextMixin, LoginRequiredMixin, UpdateView):
    model = Imovel
    form_class = ImovelForm
    extra_context = {'titulo': 'Editar imóvel', 'voltar': reverse_lazy('imovel_list')}

    def form_valid(self, form):
        messages.success(self.request, 'Imóvel atualizado com sucesso.')
        return super().form_valid(form)


class ImovelDeleteView(LoginRequiredMixin, DeleteView):
    model = Imovel
    template_name = 'confirmar_exclusao.html'
    success_url = reverse_lazy('imovel_list')

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update({'voltar': self.success_url, 'aviso': 'Imóveis que já têm análises não podem ser excluídos.'})
        return ctx

    def form_valid(self, form):
        try:
            response = super().form_valid(form)
        except ProtectedError:
            messages.error(self.request, 'Este imóvel possui análises registradas e não pode ser excluído.')
            return redirect('imovel_detail', pk=self.object.pk)
        messages.success(self.request, 'Imóvel excluído.')
        return response
