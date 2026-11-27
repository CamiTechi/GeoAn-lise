from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models
from django.urls import reverse

from imoveis.models import Imovel


class FonteDeDados(models.Model):
    """Órgão ou base pública consultada (CAR/SICAR, SIGEF, ANM...)."""

    nome = models.CharField('Nome', max_length=80, unique=True)
    orgao = models.CharField('Órgão responsável', max_length=120)
    url_consulta = models.URLField('Endereço de consulta', blank=True)
    camada_geojson = models.FileField(
        'Camada importada (GeoJSON)', upload_to='camadas/', blank=True,
        validators=[FileExtensionValidator(['geojson', 'json'])],
        help_text='Arquivo público baixado do órgão e convertido para GeoJSON (longitude/latitude).')
    ativa = models.BooleanField('Ativa', default=True)

    class Meta:
        ordering = ['nome']
        verbose_name = 'fonte de dados'
        verbose_name_plural = 'fontes de dados'

    def __str__(self):
        return self.nome


class Analise(models.Model):
    class Status(models.TextChoices):
        CONCLUIDA = 'concluida', 'Concluída'

    imovel = models.ForeignKey(Imovel, on_delete=models.PROTECT, related_name='analises', verbose_name='Imóvel')
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                related_name='analises', verbose_name='Analista')
    data_hora = models.DateTimeField('Data e hora', auto_now_add=True)  # RN-05
    status = models.CharField('Situação', max_length=20, choices=Status.choices, default=Status.CONCLUIDA)
    observacoes = models.TextField('Observações', blank=True)

    class Meta:
        ordering = ['-data_hora']
        verbose_name = 'análise'
        verbose_name_plural = 'análises'

    def __str__(self):
        return f'Análise #{self.pk} - {self.imovel.nome}'

    def get_absolute_url(self):
        return reverse('analise_detail', args=[self.pk])

    @property
    def tem_pendencias(self):
        return self.resultados.filter(situacao=ResultadoFonte.Situacao.SOBREPOSICAO).exists()


class ResultadoFonte(models.Model):
    class Situacao(models.TextChoices):
        SEM_OCORRENCIA = 'sem_ocorrencia', 'Sem sobreposição'
        SOBREPOSICAO = 'sobreposicao', 'Sobreposição encontrada'
        NAO_VERIFICADO = 'nao_verificado', 'Não verificado (sem camada importada)'
        INDISPONIVEL = 'indisponivel', 'Fonte indisponível'

    analise = models.ForeignKey(Analise, on_delete=models.CASCADE, related_name='resultados')
    fonte = models.ForeignKey(FonteDeDados, on_delete=models.PROTECT, related_name='resultados')
    situacao = models.CharField('Situação', max_length=20, choices=Situacao.choices)
    detalhe = models.TextField('Detalhe', blank=True)

    class Meta:
        ordering = ['fonte__nome']

    def __str__(self):
        return f'{self.fonte} - {self.get_situacao_display()}'


class Relatorio(models.Model):
    analise = models.OneToOneField(Analise, on_delete=models.CASCADE, related_name='relatorio')
    data_geracao = models.DateTimeField('Gerado em', auto_now=True)
    resumo = models.TextField('Resumo', blank=True)
    arquivo_pdf = models.FileField('Arquivo PDF', upload_to='relatorios/%Y/%m/')

    class Meta:
        verbose_name = 'relatório'
        verbose_name_plural = 'relatórios'

    def __str__(self):
        return f'Relatório da análise #{self.analise_id}'
