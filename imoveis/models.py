from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.urls import reverse

from clientes.models import Cliente

from .geo import GeometriaInvalida, carregar_geometria
from .validators import validar_codigo_sigef, validar_geojson, validar_numero_car

UFS = [(uf, uf) for uf in (
    'AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO'.split())]


class Imovel(models.Model):
    """Propriedade rural de um cliente."""

    cliente = models.ForeignKey(Cliente, on_delete=models.PROTECT, related_name='imoveis', verbose_name='Cliente')  # RN-02
    nome = models.CharField('Nome do imóvel', max_length=150)
    matricula = models.CharField('Matrícula', max_length=50)
    municipio = models.CharField('Município', max_length=100)
    uf = models.CharField('UF', max_length=2, choices=UFS, default='MT')
    area_ha = models.DecimalField('Área (ha)', max_digits=12, decimal_places=4,
                                  validators=[MinValueValidator(Decimal('0.0001'), 'A área deve ser maior que zero.')])  # RN-04
    numero_car = models.CharField('Número do CAR', max_length=60, blank=True, validators=[validar_numero_car])
    codigo_sigef = models.CharField('Código SIGEF', max_length=36, blank=True, validators=[validar_codigo_sigef])
    geometria = models.TextField('Limites (GeoJSON)', blank=True, validators=[validar_geojson],
                                 help_text='Cole o GeoJSON do polígono do imóvel (coordenadas em longitude/latitude).')
    criado_em = models.DateTimeField('Cadastrado em', auto_now_add=True)

    class Meta:
        ordering = ['nome']
        verbose_name_plural = 'imóveis'
        constraints = [
            models.UniqueConstraint(fields=['numero_car'], condition=~Q(numero_car=''), name='car_unico_quando_informado'),
        ]

    def __str__(self):
        return f'{self.nome} (mat. {self.matricula})'

    def get_absolute_url(self):
        return reverse('imovel_detail', args=[self.pk])

    def tem_dados_para_analise(self):
        """A análise precisa do número do CAR e/ou do código SIGEF."""
        return bool(self.numero_car or self.codigo_sigef)

    def geometria_shapely(self):
        if not self.geometria:
            return None
        try:
            return carregar_geometria(self.geometria)
        except GeometriaInvalida:
            return None


TAMANHO_MAXIMO_MB = 15


def validar_tamanho_arquivo(arquivo):
    if arquivo.size > TAMANHO_MAXIMO_MB * 1024 * 1024:
        raise ValidationError(f'O arquivo deve ter no máximo {TAMANHO_MAXIMO_MB} MB.')


class Documento(models.Model):
    """Documento oficial público ligado a um imóvel (ART, matrícula, recibo do CAR, certidão do SIGEF...)."""

    class Tipo(models.TextChoices):
        ART = 'art', 'ART (CREA/CFT)'
        MATRICULA = 'matricula', 'Matrícula / certidão do cartório'
        CAR = 'car', 'Recibo ou demonstrativo do CAR'
        SIGEF = 'sigef', 'Certidão ou parcela do SIGEF'
        SEMA = 'sema', 'SEMA (licença, embargo, multa)'
        CCIR = 'ccir', 'CCIR / ITR'
        OUTRO = 'outro', 'Outro'

    imovel = models.ForeignKey(Imovel, on_delete=models.CASCADE, related_name='documentos', verbose_name='Imóvel')
    tipo = models.CharField('Tipo', max_length=20, choices=Tipo.choices)
    titulo = models.CharField('Título ou número', max_length=150, help_text='Ex.: ART nº 1234567/2026')
    arquivo = models.FileField('Arquivo (PDF ou imagem)', upload_to='documentos/%Y/%m/',
                               validators=[FileExtensionValidator(['pdf', 'png', 'jpg', 'jpeg']), validar_tamanho_arquivo])
    url_origem = models.URLField('Endereço oficial de origem', blank=True, help_text='Site onde o documento foi obtido (opcional).')
    data_documento = models.DateField('Data do documento', null=True, blank=True)
    enviado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    enviado_em = models.DateTimeField('Enviado em', auto_now_add=True)

    class Meta:
        ordering = ['tipo', '-enviado_em']

    def __str__(self):
        return f'{self.get_tipo_display()}: {self.titulo}'
