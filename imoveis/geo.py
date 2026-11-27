"""Funções de apoio para trabalhar com geometrias GeoJSON (usa a biblioteca Shapely)."""
import json
import math

from shapely.geometry import shape
from shapely.ops import unary_union
from shapely.validation import make_valid


class GeometriaInvalida(ValueError):
    pass


def _geometrias_de(dados):
    tipo = dados.get('type')
    if tipo == 'FeatureCollection':
        for f in dados.get('features', []):
            yield from _geometrias_de(f)
    elif tipo == 'Feature':
        if dados.get('geometry'):
            yield shape(dados['geometry'])
    elif tipo in ('Polygon', 'MultiPolygon'):
        yield shape(dados)
    else:
        raise GeometriaInvalida('Informe um GeoJSON do tipo Polygon, MultiPolygon, Feature ou FeatureCollection.')


def carregar_geometria(texto):
    """Converte um texto GeoJSON em uma geometria poligonal do Shapely (coordenadas em longitude/latitude)."""
    try:
        dados = json.loads(texto)
    except (TypeError, ValueError):
        raise GeometriaInvalida('O texto informado não é um JSON válido.')
    if not isinstance(dados, dict):
        raise GeometriaInvalida('O GeoJSON deve ser um objeto.')
    try:
        geoms = [g for g in _geometrias_de(dados) if not g.is_empty]
    except GeometriaInvalida:
        raise
    except Exception:
        raise GeometriaInvalida('Não foi possível ler as coordenadas do GeoJSON.')
    if not geoms:
        raise GeometriaInvalida('O GeoJSON não contém nenhuma geometria.')
    geom = unary_union([make_valid(g) for g in geoms])
    # make_valid pode devolver coleções; mantemos apenas a parte poligonal
    if geom.geom_type not in ('Polygon', 'MultiPolygon'):
        poligonos = [g for g in getattr(geom, 'geoms', []) if g.geom_type in ('Polygon', 'MultiPolygon')]
        if not poligonos:
            raise GeometriaInvalida('A geometria deve ser um polígono (limites do imóvel).')
        geom = unary_union(poligonos)
    if geom.area == 0:
        raise GeometriaInvalida('A geometria informada não tem área.')
    return geom


def area_ha(geom):
    """Área aproximada em hectares para coordenadas em graus (boa para imóveis pequenos e médios)."""
    if geom.is_empty:
        return 0.0
    lat = geom.centroid.y
    m_lat = 111_320.0
    m_lon = 111_320.0 * math.cos(math.radians(lat))
    return geom.area * m_lat * m_lon / 10_000


def pontos_svg(geom, largura=360, altura=240, margem=12):
    """Devolve as strings 'x,y x,y ...' (uma por polígono) para desenhar a geometria em um SVG."""
    minx, miny, maxx, maxy = geom.bounds
    dx, dy = (maxx - minx) or 1e-9, (maxy - miny) or 1e-9
    escala = min((largura - 2 * margem) / dx, (altura - 2 * margem) / dy)
    off_x = (largura - dx * escala) / 2
    off_y = (altura - dy * escala) / 2
    partes = geom.geoms if geom.geom_type == 'MultiPolygon' else [geom]
    saida = []
    for poligono in partes:
        pts = [(off_x + (x - minx) * escala, altura - (off_y + (y - miny) * escala))
               for x, y in poligono.exterior.coords]
        saida.append(' '.join(f'{x:.1f},{y:.1f}' for x, y in pts))
    return saida
