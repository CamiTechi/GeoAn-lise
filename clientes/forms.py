from django import forms

from .models import Cliente
from .validators import somente_digitos, validar_cpf_cnpj


class ClienteForm(forms.ModelForm):
    # Aceita com ou sem pontuação; o model guarda apenas os dígitos.
    cpf_cnpj = forms.CharField(label='CPF/CNPJ', max_length=18, validators=[validar_cpf_cnpj])

    class Meta:
        model = Cliente
        fields = ['nome', 'cpf_cnpj', 'telefone', 'email']

    def clean_cpf_cnpj(self):
        return somente_digitos(self.cleaned_data['cpf_cnpj'])
