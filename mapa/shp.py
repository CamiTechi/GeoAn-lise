"""Geração de shapefile (zip com .shp, .shx, .dbf, .prj e .cpg) a partir de geometrias do Shapely."""
import io
import re
import unicodedata
import zipfile

import shapefile  # biblioteca pyshp
from shapely.geometry import mapping
from shapely.validation import make_valid

# Sistema de coordenadas WGS 84 (graus), o mesmo do GeoJSON
PRJ_WGS84 = ('GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137.0,298.257223563]],'
             'PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]]')


def so_poligonos(geom):
    """Devolve só a parte poligonal da geometria (ou None)."""
    geom = make_valid(geom)
    if geom.geom_type in ('Polygon', 'MultiPolygon'):
        return geom
    partes = [g for g in getattr(geom, 'geoms', []) if g.geom_type in ('Polygon', 'MultiPolygon')]
    if not partes:
        return None
    from shapely.ops import unary_union
    return unary_union(partes)


def _nome_campo(texto, usados):
    """Nomes de campo do .dbf: até 10 caracteres, sem acento, sem repetição."""
    base = unicodedata.normalize('NFKD', str(texto)).encode('ascii', 'ignore').decode()
    base = re.sub(r'[^A-Za-z0-9_]', '_', base)[:10] or 'campo'
    nome, n = base, 1
    while nome.lower() in usados:
        sufixo = str(n)
        nome = base[:10 - len(sufixo)] + sufixo
        n += 1
    usados.add(nome.lower())
    return nome


def gerar_zip(nome_base, registros):
    """registros: lista de (geometria_shapely, dict de atributos). Retorna os bytes do .zip."""
    registros = [(so_poligonos(g), a) for g, a in registros]
    registros = [(g, a) for g, a in registros if g is not None]
    chaves = []
    for _, atributos in registros:
        for k in atributos:
            if k not in chaves:
                chaves.append(k)

    shp, shx, dbf = io.BytesIO(), io.BytesIO(), io.BytesIO()
    w = shapefile.Writer(shp=shp, shx=shx, dbf=dbf, shapeType=shapefile.POLYGON, encoding='utf-8')
    usados = set()
    for k in chaves:
        w.field(_nome_campo(k, usados), 'C', size=254)
    for geom, atributos in registros:
        w.shape(mapping(geom))
        w.record(*[str(atributos.get(k, ''))[:254] for k in chaves])
    w.close()

    saida = io.BytesIO()
    with zipfile.ZipFile(saida, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr(f'{nome_base}.shp', shp.getvalue())
        z.writestr(f'{nome_base}.shx', shx.getvalue())
        z.writestr(f'{nome_base}.dbf', dbf.getvalue())
        z.writestr(f'{nome_base}.prj', PRJ_WGS84)
        z.writestr(f'{nome_base}.cpg', 'UTF-8')
    return saida.getvalue()
