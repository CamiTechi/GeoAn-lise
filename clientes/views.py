from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import ProtectedError, Q
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from .forms import ClienteForm
from .models import Cliente
from .validators import somente_digitos


class ClienteListView(LoginRequiredMixin, ListView):
    model = Cliente
    paginate_by = 10
    template_name = 'clientes/cliente_list.html'

    def get_queryset(self):
        qs = super().get_queryset()
        q = self.request.GET.get('q', '').strip()
        if q:
            filtro = Q(nome__icontains=q)
            digitos = somente_digitos(q)
            if digitos:
                filtro |= Q(cpf_cnpj__icontains=digitos)
            qs = qs.filter(filtro)
        return qs


class ClienteCreateView(LoginRequiredMixin, CreateView):
    model = Cliente
    form_class = ClienteForm
    template_name = 'form.html'
    success_url = reverse_lazy('cliente_list')
    extra_context = {'titulo': 'Novo cliente', 'voltar': reverse_lazy('cliente_list')}

    def form_valid(self, form):
        messages.success(self.request, 'Cliente cadastrado com sucesso.')
        return super().form_valid(form)


class ClienteUpdateView(LoginRequiredMixin, UpdateView):
    model = Cliente
    form_class = ClienteForm
    template_name = 'form.html'
    success_url = reverse_lazy('cliente_list')
    extra_context = {'titulo': 'Editar cliente', 'voltar': reverse_lazy('cliente_list')}

    def get_initial(self):
        # mostra o CPF/CNPJ formatado na edição
        return {'cpf_cnpj': self.object.cpf_cnpj_formatado}

    def form_valid(self, form):
        messages.success(self.request, 'Cliente atualizado com sucesso.')
        return super().form_valid(form)


class ClienteDeleteView(LoginRequiredMixin, DeleteView):
    model = Cliente
    template_name = 'confirmar_exclusao.html'
    success_url = reverse_lazy('cliente_list')

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update({'voltar': self.success_url, 'aviso': 'Clientes com imóveis cadastrados não podem ser excluídos.'})
        return ctx

    def form_valid(self, form):
        try:
            response = super().form_valid(form)
        except ProtectedError:
            messages.error(self.request, 'Este cliente possui imóveis cadastrados e não pode ser excluído.')
            return redirect('cliente_list')
        messages.success(self.request, 'Cliente excluído.')
        return response
