from django import forms

from .models import FonteDeDados


class FonteForm(forms.ModelForm):
    class Meta:
        model = FonteDeDados
        fields = ['nome', 'orgao', 'url_consulta', 'camada_geojson', 'ativa']


class AnaliseForm(forms.Form):
    fontes = forms.ModelMultipleChoiceField(
        label='Fontes a consultar', queryset=FonteDeDados.objects.none(),
        widget=forms.CheckboxSelectMultiple, error_messages={'required': 'Selecione ao menos uma fonte.'})

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['fontes'].queryset = FonteDeDados.objects.filter(ativa=True)
