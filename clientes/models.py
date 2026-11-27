from django.db import models
from django.urls import reverse

from .validators import formatar_cpf_cnpj, validar_cpf_cnpj


class Cliente(models.Model):
    """Proprietário ou responsável por um ou mais imóveis."""

    nome = models.CharField('Nome', max_length=150)
    # Guardado somente com dígitos; RN-01: válido e único.
    cpf_cnpj = models.CharField('CPF/CNPJ', max_length=14, unique=True, validators=[validar_cpf_cnpj],
                                error_messages={'unique': 'Já existe um cliente com este CPF/CNPJ.'})
    telefone = models.CharField('Telefone', max_length=20, blank=True)
    email = models.EmailField('E-mail', blank=True)
    criado_em = models.DateTimeField('Cadastrado em', auto_now_add=True)

    class Meta:
        ordering = ['nome']

    def __str__(self):
        return self.nome

    @property
    def cpf_cnpj_formatado(self):
        return formatar_cpf_cnpj(self.cpf_cnpj)

    def get_absolute_url(self):
        return reverse('cliente_update', args=[self.pk])
