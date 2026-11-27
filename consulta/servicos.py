"""Busca de clientes/imóveis e preparação das camadas próximas de um imóvel (usada no mapa e no PDF do mapa)."""
from django.db.models import Q
from shapely.geometry import shape
from shapely.validation import make_valid

from analises.services import LIMITE_AREA_HA
from clientes.models import Cliente
from clientes.validators import somente_digitos
from imoveis.geo import area_ha
from imoveis.models import Imovel
from mapa.views import FonteIndisponivel, fontes_com_cor, ler_features

LIMITE_RESULTADOS = 50
RAIO_GRAUS = 0.01   # ≈ 1 km ao redor do imóvel


def buscar(texto):
    """Procura por nome do cliente, CPF/CNPJ, matrícula, nome do imóvel, CAR, SIGEF ou município."""
    texto = (texto or '').strip()
    if not texto:
        return [], []
    digitos = somente_digitos(texto)
    filtro_imovel = (Q(matricula__icontains=texto) | Q(nome__icontains=texto) | Q(numero_car__icontains=texto)
                     | Q(codigo_sigef__icontains=texto) | Q(municipio__icontains=texto) | Q(cliente__nome__icontains=texto))
    filtro_cliente = Q(nome__icontains=texto)
    if len(digitos) >= 3:
        filtro_imovel |= Q(cliente__cpf_cnpj__contains=digitos)
        filtro_cliente |= Q(cpf_cnpj__contains=digitos)
    imoveis = list(Imovel.objects.select_related('cliente').filter(filtro_imovel).distinct()[:LIMITE_RESULTADOS])
    clientes = list(Cliente.objects.filter(filtro_cliente).filter(imoveis__isnull=True)[:LIMITE_RESULTADOS])
    return imoveis, clientes


def camadas_proximas(imovel, geom):
    """Para cada base com camada: as feições que tocam a área ao redor do imóvel.

    Devolve [{'fonte', 'cor', 'erro', 'feicoes': [(propriedades, geometria, sobrepoe)]}].
    """
    zona = geom.buffer(RAIO_GRAUS)
    saida = []
    for fonte, cor in fontes_com_cor():
        item = {'fonte': fonte, 'cor': cor, 'erro': False, 'feicoes': []}
        try:
            feicoes = ler_features(fonte)
        except FonteIndisponivel:
            item['erro'] = True
            saida.append(item)
            continue
        for indice, f in enumerate(feicoes):
            try:
                g = make_valid(shape(f['geometry']))
            except Exception:
                continue
            if not g.intersects(zona):
                continue
            props = dict(f.get('properties') or {})
            props['_id'] = indice
            sobrepoe = g.intersects(geom) and area_ha(g.intersection(geom)) > LIMITE_AREA_HA
            item['feicoes'].append((props, g, sobrepoe))
        saida.append(item)
    return saida
