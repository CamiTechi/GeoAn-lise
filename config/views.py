from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import TemplateView

from analises.models import Analise
from clientes.models import Cliente
from imoveis.models import Imovel


class HomeView(LoginRequiredMixin, TemplateView):
    template_name = 'home.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update({
            'total_clientes': Cliente.objects.count(),
            'total_imoveis': Imovel.objects.count(),
            'total_analises': Analise.objects.count(),
            'ultimas_analises': Analise.objects.select_related('imovel', 'usuario')[:5],
        })
        return ctx
