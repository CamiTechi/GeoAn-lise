import re

from django.core.exceptions import ValidationError

from .geo import GeometriaInvalida, carregar_geometria

# O número do CAR tem formatos diferentes (o padrão nacional é UF-código IBGE do município-código de 32 caracteres,
# mas existem números menores e de sistemas estaduais). Por isso aceitamos de 3 a 60 caracteres entre letras, números,
# hífen, barra, ponto e espaço, começando e terminando com letra ou número.
RE_CAR = re.compile(r'^[A-Za-z0-9][A-Za-z0-9./\- ]{1,58}[A-Za-z0-9]$')
# O código da parcela no SIGEF é um UUID.
RE_SIGEF = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')


def validar_numero_car(valor):
    """RN-03: o número do CAR, quando informado, deve ter um formato plausível (aceita números menores e estaduais)."""
    if valor and not RE_CAR.match(valor.strip()):
        raise ValidationError('Número do CAR inválido. Use de 3 a 60 caracteres entre letras, números, hífen, barra ou ponto '
                              '(ex.: MT-5103403-A1B2C3D4E5F60718293A4B5C6D7E8F90 ou MT-12345/2015).')


def validar_codigo_sigef(valor):
    """RN-03: o código SIGEF, quando informado, deve seguir o formato oficial (UUID)."""
    if valor and not RE_SIGEF.match(valor.lower()):
        raise ValidationError('Código SIGEF em formato inválido. Exemplo: 3f2b8c1e-7a4d-4e2b-9c6a-1d5e8f0a7b34.')


def validar_geojson(valor):
    if not valor:
        return
    try:
        carregar_geometria(valor)
    except GeometriaInvalida as erro:
        raise ValidationError(str(erro))
