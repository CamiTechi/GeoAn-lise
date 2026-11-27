import logging

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db.models import ProtectedError, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from imoveis.models import Imovel

from .forms import AnaliseForm, FonteForm
from .models import Analise, FonteDeDados
from .services import AnaliseNaoRegistrada, executar_analise, gerar_relatorio

logger = logging.getLogger(__name__)


class StaffRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Somente administradores (is_staff) gerenciam as fontes de dados."""

    def test_func(self):
        return self.request.user.is_staff

    def handle_no_permission(self):
        if self.request.user.is_authenticated:
            messages.error(self.request, 'Apenas administradores podem gerenciar as fontes de dados.')
            return redirect('home')
        return super().handle_no_permission()


# ------------------------------------------------------------------ análises
class AnalisarImovelView(LoginRequiredMixin, View):
    template_name = 'analises/analisar.html'

    def _imovel(self, pk):
        return get_object_or_404(Imovel.objects.select_related('cliente'), pk=pk)

    def get(self, request, pk):
        imovel = self._imovel(pk)
        if not imovel.tem_dados_para_analise():  # exceção 2a do caso de uso
            messages.error(request, 'Este imóvel não tem número do CAR nem código SIGEF. Complete o cadastro para analisar.')
            return redirect('imovel_update', pk=imovel.pk)
        return render(request, self.template_name, {'imovel': imovel, 'form': AnaliseForm()})

    def post(self, request, pk):
        imovel = self._imovel(pk)
        if not imovel.tem_dados_para_analise():
            return redirect('imovel_update', pk=imovel.pk)
        form = AnaliseForm(request.POST)
        if form.is_valid():
            try:
                analise, indisponiveis = executar_analise(imovel, request.user, list(form.cleaned_data['fontes']))
            except AnaliseNaoRegistrada as erro:  # exceção 4a: nenhuma fonte respondeu
                messages.error(request, str(erro))
            else:
                if indisponiveis:
                    nomes = ', '.join(f.nome for f in indisponiveis)
                    messages.warning(request, f'Fonte(s) indisponível(is): {nomes}. A análise foi concluída com as demais.')
                messages.success(request, 'Análise concluída e registrada.')
                return redirect(analise)
        return render(request, self.template_name, {'imovel': imovel, 'form': form})


class AnaliseListView(LoginRequiredMixin, ListView):
    """Histórico de análises (RF005), com filtro por imóvel/cliente."""
    model = Analise
    paginate_by = 10
    template_name = 'analises/analise_list.html'

    def get_queryset(self):
        qs = super().get_queryset().select_related('imovel', 'imovel__cliente', 'usuario', 'relatorio')
        q = self.request.GET.get('q', '').strip()
        if q:
            qs = qs.filter(Q(imovel__nome__icontains=q) | Q(imovel__matricula__icontains=q) | Q(imovel__cliente__nome__icontains=q))
        return qs


class AnaliseDetailView(LoginRequiredMixin, DetailView):
    model = Analise
    template_name = 'analises/analise_detail.html'

    def get_queryset(self):
        return super().get_queryset().select_related('imovel', 'imovel__cliente', 'usuario')


# ------------------------------------------------------------------ relatório
class GerarRelatorioView(LoginRequiredMixin, View):
    def post(self, request, pk):
        analise = get_object_or_404(Analise, pk=pk)
        try:
            gerar_relatorio(analise)
        except Exception:  # exceção 7: falha na geração do arquivo
            logger.exception('Falha ao gerar o relatório da análise %s', pk)
            messages.error(request, 'Não foi possível gerar o arquivo do relatório. Tente novamente.')
        else:
            messages.success(request, 'Relatório gerado. Use o botão para baixar o PDF.')
        return redirect(analise)


class BaixarRelatorioView(LoginRequiredMixin, View):
    def get(self, request, pk):
        analise = get_object_or_404(Analise, pk=pk)
        relatorio = getattr(analise, 'relatorio', None)
        if relatorio is None or not relatorio.arquivo_pdf:
            raise Http404('Relatório ainda não gerado.')
        return FileResponse(relatorio.arquivo_pdf.open('rb'), content_type='application/pdf',
                            as_attachment=request.GET.get('baixar') == '1',
                            filename=f'relatorio_analise_{analise.pk}.pdf')


# ------------------------------------------------------------------ fontes de dados
class FonteListView(StaffRequiredMixin, ListView):
    model = FonteDeDados
    template_name = 'analises/fonte_list.html'


class FonteCreateView(StaffRequiredMixin, CreateView):
    model = FonteDeDados
    form_class = FonteForm
    template_name = 'form.html'
    success_url = reverse_lazy('fonte_list')
    extra_context = {'titulo': 'Nova fonte de dados', 'voltar': reverse_lazy('fonte_list'), 'multipart': True}

    def form_valid(self, form):
        messages.success(self.request, 'Fonte cadastrada.')
        return super().form_valid(form)


class FonteUpdateView(StaffRequiredMixin, UpdateView):
    model = FonteDeDados
    form_class = FonteForm
    template_name = 'form.html'
    success_url = reverse_lazy('fonte_list')
    extra_context = {'titulo': 'Editar fonte de dados', 'voltar': reverse_lazy('fonte_list'), 'multipart': True}

    def form_valid(self, form):
        messages.success(self.request, 'Fonte atualizada.')
        return super().form_valid(form)


class FonteDeleteView(StaffRequiredMixin, DeleteView):
    model = FonteDeDados
    template_name = 'confirmar_exclusao.html'
    success_url = reverse_lazy('fonte_list')

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update({'voltar': self.success_url, 'aviso': 'Fontes já usadas em análises não podem ser excluídas; desative-as.'})
        return ctx

    def form_valid(self, form):
        try:
            response = super().form_valid(form)
        except ProtectedError:
            messages.error(self.request, 'Esta fonte já foi usada em análises e não pode ser excluída. Desmarque "Ativa" para ocultá-la.')
            return redirect('fonte_list')
        messages.success(self.request, 'Fonte excluída.')
        return response
