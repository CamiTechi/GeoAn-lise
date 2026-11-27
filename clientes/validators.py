import re

from django.core.exceptions import ValidationError


def somente_digitos(valor):
    return re.sub(r'\D', '', valor or '')


def cpf_valido(d):
    if len(d) != 11 or d == d[0] * 11:
        return False
    for n in (9, 10):
        soma = sum(int(d[i]) * (n + 1 - i) for i in range(n))
        if (soma * 10) % 11 % 10 != int(d[n]):
            return False
    return True


def cnpj_valido(d):
    if len(d) != 14 or d == d[0] * 14:
        return False

    def digito(base):
        pesos = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2] if len(base) == 12 else [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
        resto = sum(int(x) * p for x, p in zip(base, pesos)) % 11
        return '0' if resto < 2 else str(11 - resto)

    d1 = digito(d[:12])
    d2 = digito(d[:12] + d1)
    return d[12:] == d1 + d2


def validar_cpf_cnpj(valor):
    """RN-01: o CPF/CNPJ do cliente deve ser válido."""
    d = somente_digitos(valor)
    if len(d) == 11 and cpf_valido(d):
        return
    if len(d) == 14 and cnpj_valido(d):
        return
    raise ValidationError('CPF/CNPJ inválido.')


def formatar_cpf_cnpj(valor):
    d = somente_digitos(valor)
    if len(d) == 11:
        return f'{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}'
    if len(d) == 14:
        return f'{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}'
    return valor
