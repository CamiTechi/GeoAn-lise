from decimal import Decimal

from django import forms
from django.core.validators import FileExtensionValidator

from . import coordenadas
from .geo import GeometriaInvalida, area_ha, carregar_geometria

from .models import Documento, Imovel


class ImovelForm(forms.ModelForm):
    """Cadastro do imóvel. Os limites podem vir do desenho no mapa, de coordenadas coladas ou de um arquivo."""

    SISTEMAS = [('', 'Graus (latitude e longitude)')] + [(str(z), f'UTM, fuso {z} Sul') for z in range(18, 26)]
    coordenadas_texto = forms.CharField(
        label='Coordenadas dos vértices', required=False,
        widget=forms.Textarea(attrs={'rows': 6, 'placeholder': "-15°12'45,226\", -55°27'16,075\"\n-15,2130 -55,4551\n..."}),
        help_text='Uma linha por vértice, na ordem do contorno. Pode colar a tabela do memorial.')
    sistema = forms.ChoiceField(label='Formato das coordenadas', required=False, choices=SISTEMAS)
    arquivo_limites = forms.FileField(
        label='Arquivo do imóvel', required=False,
        validators=[FileExtensionValidator(['zip', 'kml', 'kmz', 'geojson', 'json'])],
        help_text='Shapefile (.zip), KML, KMZ ou GeoJSON, de até 10 MB.')

    class Meta:
        model = Imovel
        fields = ['cliente', 'nome', 'matricula', 'municipio', 'uf', 'area_ha', 'numero_car', 'codigo_sigef', 'geometria']
        widgets = {'geometria': forms.Textarea(attrs={'rows': 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['cliente'].empty_label = 'Selecione o cliente'
        self.fields['area_ha'].required = False
        self.fields['area_ha'].help_text = 'Se deixar em branco, o sistema calcula pelo desenho dos limites.'

    def clean_numero_car(self):
        return self.cleaned_data['numero_car'].strip().upper()

    def clean_codigo_sigef(self):
        return self.cleaned_data['codigo_sigef'].strip().lower()

    def clean_geometria(self):
        return self.cleaned_data['geometria'].strip()

    def clean(self):
        dados = super().clean()
        # Prioridade: GeoJSON/desenho > coordenadas coladas > arquivo
        if not dados.get('geometria'):
            try:
                if (dados.get('coordenadas_texto') or '').strip():
                    fuso = int(dados['sistema']) if dados.get('sistema') else None
                    dados['geometria'] = coordenadas.poligono_de_pontos(coordenadas.parse_pontos(dados['coordenadas_texto'], fuso))
                elif dados.get('arquivo_limites'):
                    dados['geometria'] = coordenadas.geojson_do_arquivo(dados['arquivo_limites']).strip()
            except coordenadas.CoordenadaInvalida as erro:
                campo = 'coordenadas_texto' if (dados.get('coordenadas_texto') or '').strip() else 'arquivo_limites'
                self.add_error(campo, str(erro))
        # Área: se não foi informada, calcula pelo desenho
        if dados.get('geometria') and dados.get('area_ha') is None and not self.errors.get('geometria'):
            try:
                dados['area_ha'] = Decimal(str(round(area_ha(carregar_geometria(dados['geometria'])), 4)))
            except GeometriaInvalida:
                pass   # o validador do campo mostra o erro
        if dados.get('area_ha') is None and not self.errors:
            self.add_error('area_ha', 'Informe a área ou os limites do imóvel (o sistema calcula a área pelo desenho).')
        return dados


class DocumentoForm(forms.ModelForm):
    class Meta:
        model = Documento
        fields = ['tipo', 'titulo', 'arquivo', 'url_origem', 'data_documento']
        widgets = {'data_documento': forms.DateInput(attrs={'type': 'date'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['tipo'].choices = [('', 'Selecione o tipo')] + [c for c in self.fields['tipo'].choices if c[0]]
