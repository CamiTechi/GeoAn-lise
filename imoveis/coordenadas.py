"""Conversão amigável de coordenadas e arquivos em um polígono GeoJSON (graus decimais, longitude/latitude).

Aceita: graus decimais, graus-minutos-segundos, UTM (E, N + fuso) e arquivos GeoJSON, KML, KMZ e shapefile (.zip).
"""
import io
import json
import math
import re
import zipfile
from xml.etree import ElementTree

import shapefile  # pyshp
from shapely.geometry import MultiPolygon, Polygon, mapping, shape
from shapely.ops import unary_union

LAT_MIN, LAT_MAX, LON_MIN, LON_MAX = -35.0, 6.0, -75.0, -27.0   # Brasil
LIMITE_ARQUIVO = 10 * 1024 * 1024


class CoordenadaInvalida(ValueError):
    pass


# ------------------------------------------------------------------ UTM → graus
def utm_para_geo(leste, norte, fuso, sul=True):
    """Converte UTM (SIRGAS 2000/WGS 84) para (latitude, longitude) em graus. Séries de Krüger."""
    a, f, k0 = 6378137.0, 1 / 298.257222101, 0.9996
    n = f / (2 - f)
    A = a / (1 + n) * (1 + n ** 2 / 4 + n ** 4 / 64)
    beta = [n / 2 - 2 * n ** 2 / 3 + 37 * n ** 3 / 96 - n ** 4 / 360,
            n ** 2 / 48 + n ** 3 / 15 - 437 * n ** 4 / 1440,
            17 * n ** 3 / 480 - 37 * n ** 4 / 840,
            4397 * n ** 4 / 161280]
    delta = [2 * n - 2 * n ** 2 / 3 - 2 * n ** 3, 7 * n ** 2 / 3 - 8 * n ** 3 / 5, 56 * n ** 3 / 15, 4279 * n ** 4 / 630]
    xi = (norte - (10_000_000 if sul else 0)) / (k0 * A)
    eta = (leste - 500_000) / (k0 * A)
    xi_l = xi - sum(b * math.sin(2 * j * xi) * math.cosh(2 * j * eta) for j, b in enumerate(beta, 1))
    eta_l = eta - sum(b * math.cos(2 * j * xi) * math.sinh(2 * j * eta) for j, b in enumerate(beta, 1))
    chi = math.asin(math.sin(xi_l) / math.cosh(eta_l))
    lat = chi + sum(d * math.sin(2 * j * chi) for j, d in enumerate(delta, 1))
    lon = math.radians(6 * fuso - 183) + math.atan2(math.sinh(eta_l), math.cos(xi_l))
    return math.degrees(lat), math.degrees(lon)


# ------------------------------------------------------------------ texto colado
_NORMALIZA = str.maketrans({'−': '-', '–': '-', 'º': '°', '˚': '°', '′': "'", '’': "'", '´': "'", '″': '"', '“': '"', '”': '"'})
RE_DMS = re.compile(r"""(?P<sinal>[-+])?\s*(?P<g>\d{1,3})\s*°\s*(?P<m>\d{1,2})\s*'\s*(?P<s>\d{1,2}(?:[.,]\d+)?)\s*(?:"|'')?\s*(?P<h>[NSEWLOnsewlo])?""")
RE_DEC = re.compile(r'(?<![\w.,])[-+]?\d{1,3}\.\d+')
RE_NUM_UTM = re.compile(r'\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?')


def _numero_br(token):
    if re.fullmatch(r'\d{1,3}(\.\d{3})+(,\d+)?', token):
        return float(token.replace('.', '').replace(',', '.'))
    return float(token.replace(',', '.'))


def _ordenar(a, b, dica_a=None):
    """Decide qual valor é latitude e qual é longitude (aceita a ordem trocada)."""
    troca = dica_a == 'lon' or (dica_a is None and abs(a) > 34.5 and abs(b) <= 34.5)
    lat, lon = (b, a) if troca else (a, b)
    if not (LAT_MIN <= lat <= LAT_MAX and LON_MIN <= lon <= LON_MAX):
        raise CoordenadaInvalida('fora do Brasil; confira latitude e longitude')
    return lat, lon


def _linha_graus(linha):
    if re.search(r"[°'\"]", linha):
        achados = list(RE_DMS.finditer(linha))
        if len(achados) < 2:
            raise CoordenadaInvalida('não consegui ler os graus, minutos e segundos')
        valores, dica = [], None
        for i, m in enumerate(achados[:2]):
            v = int(m['g']) + int(m['m']) / 60 + float(m['s'].replace(',', '.')) / 3600
            h = (m['h'] or '').upper()
            if m['sinal'] == '-' or h in ('S', 'W', 'O'):
                v = -v
            elif not m['sinal'] and not h:
                v = -v          # sem sinal nem S/W: assume sul e oeste (Brasil)
            if i == 0 and h:
                dica = 'lon' if h in ('E', 'W', 'L', 'O') else 'lat'
            valores.append(v)
        return _ordenar(valores[0], valores[1], dica)
    if ';' in linha or '\t' in linha or (linha.count(',') >= 2 and '.' not in linha):
        linha = linha.replace(',', '.')
    nums = [float(x) for x in RE_DEC.findall(linha)]
    if len(nums) < 2:
        raise CoordenadaInvalida('não encontrei dois números de coordenada')
    return _ordenar(nums[0], nums[1])


def _linha_utm(linha, fuso):
    nums = [_numero_br(t) for t in RE_NUM_UTM.findall(linha)]
    nums = [x for x in nums if x >= 100_000]
    if len(nums) < 2:
        raise CoordenadaInvalida('não encontrei leste (E) e norte (N) em metros')
    leste, norte = nums[0], nums[1]
    if leste > 1_000_000 and norte < 1_000_000:
        leste, norte = norte, leste
    lat, lon = utm_para_geo(leste, norte, fuso)
    return _ordenar(lat, lon)


def parse_pontos(texto, fuso_utm=None):
    """Lê uma linha por vértice e devolve [(lon, lat), ...]. Linhas sem números (cabeçalhos) são ignoradas."""
    pontos = []
    for numero, bruta in enumerate((texto or '').splitlines(), 1):
        linha = bruta.translate(_NORMALIZA).strip()
        if not re.search(r'\d', linha) or not re.search(r'\d{2}', linha):
            continue
        try:
            lat, lon = _linha_utm(linha, fuso_utm) if fuso_utm else _linha_graus(linha)
        except CoordenadaInvalida as erro:
            raise CoordenadaInvalida(f'Linha {numero} ("{bruta.strip()[:40]}"): {erro}.')
        pontos.append((round(lon, 7), round(lat, 7)))
    return pontos


def poligono_de_pontos(pontos):
    """Fecha o polígono, confere o desenho e devolve o GeoJSON (texto)."""
    sem_repetir = [p for i, p in enumerate(pontos) if i == 0 or p != pontos[i - 1]]
    if len(sem_repetir) > 1 and sem_repetir[0] == sem_repetir[-1]:
        sem_repetir.pop()
    if len(set(sem_repetir)) < 3:
        raise CoordenadaInvalida('Um imóvel precisa de pelo menos 3 pontos diferentes (vértices); encontrei %d.' % len(set(sem_repetir)))
    poligono = Polygon(sem_repetir)
    if not poligono.is_valid:
        raise CoordenadaInvalida('Os pontos formam um desenho que se cruza. Confira a ordem dos vértices (siga o contorno do imóvel).')
    return json.dumps(mapping(poligono), separators=(',', ':'))


# ------------------------------------------------------------------ arquivos
def _bytes(upload):
    dados = upload.read()
    if len(dados) > LIMITE_ARQUIVO:
        raise CoordenadaInvalida('O arquivo é muito grande (máximo 10 MB). Envie só o contorno do imóvel.')
    return dados


def _kml_para_geojson(conteudo):
    if b'<!DOCTYPE' in conteudo.upper() or b'<!ENTITY' in conteudo.upper():
        raise CoordenadaInvalida('KML não aceito (contém declarações externas).')
    try:
        raiz = ElementTree.fromstring(conteudo)
    except ElementTree.ParseError:
        raise CoordenadaInvalida('Não consegui ler o KML.')
    poligonos = []
    for pol in raiz.findall('.//{*}Polygon'):
        aneis = []
        for rotulo in ('outerBoundaryIs', 'innerBoundaryIs'):
            for fronteira in pol.findall(f'.//{{*}}{rotulo}'):
                coords = fronteira.find('.//{*}coordinates')
                if coords is not None and coords.text:
                    pts = [tuple(map(float, c.split(',')[:2])) for c in coords.text.split()]
                    if len(pts) >= 4:
                        aneis.append(pts)
        if aneis:
            poligonos.append(Polygon(aneis[0], aneis[1:]))
    if not poligonos:
        raise CoordenadaInvalida('O KML não tem nenhum polígono.')
    return json.dumps(mapping(unary_union(poligonos)), separators=(',', ':'))


def _zip_para_geojson(conteudo):
    try:
        z = zipfile.ZipFile(io.BytesIO(conteudo))
    except zipfile.BadZipFile:
        raise CoordenadaInvalida('O .zip está corrompido.')
    nomes = {n.lower(): n for n in z.namelist() if not n.endswith('/')}
    shp = next((n for k, n in nomes.items() if k.endswith('.shp')), None)
    if shp is None:
        raise CoordenadaInvalida('O .zip não tem um arquivo .shp (shapefile).')
    base = shp[:-4]
    ler = lambda ext: z.read(nomes[(base + ext).lower()]) if (base + ext).lower() in nomes else None
    if any(z.getinfo(n).file_size > LIMITE_ARQUIVO * 3 for n in z.namelist()):
        raise CoordenadaInvalida('Arquivo muito grande dentro do .zip.')
    leitor = shapefile.Reader(shp=io.BytesIO(z.read(shp)), shx=io.BytesIO(ler('.shx')) if ler('.shx') else None,
                              dbf=io.BytesIO(ler('.dbf')) if ler('.dbf') else None)
    formas = [s for s in leitor.shapes() if s.shapeType in (5, 15, 25)]
    if not formas:
        raise CoordenadaInvalida('O shapefile não tem polígonos.')
    if len(formas) > 50:
        raise CoordenadaInvalida(f'O shapefile tem {len(formas)} polígonos. Envie um arquivo só com o imóvel.')
    prj = (ler('.prj') or b'').decode('utf-8', 'ignore')
    geoms = [shape(f.__geo_interface__) for f in formas]
    if 'PROJCS' in prj.upper():
        achado = re.search(r'UTM[_ ]zone[_ ](\d{1,2})\s*([NS])?', prj, re.I) or re.search(r'zone[_ ](\d{1,2})\s*([NS])', prj, re.I)
        if not achado:
            raise CoordenadaInvalida('O shapefile está em coordenadas projetadas desconhecidas. Exporte em graus (SIRGAS 2000 ou WGS 84).')
        fuso, sul = int(achado.group(1)), (achado.group(2) or 'S').upper() == 'S'
        geoms = [_reprojetar(g, fuso, sul) for g in geoms]
    return json.dumps(mapping(unary_union(geoms)), separators=(',', ':'))


def _reprojetar(geom, fuso, sul):
    def conv(pts):
        return [tuple(reversed(utm_para_geo(x, y, fuso, sul))) for x, y in pts]
    partes = geom.geoms if geom.geom_type == 'MultiPolygon' else [geom]
    return MultiPolygon([Polygon(conv(p.exterior.coords), [conv(i.coords) for i in p.interiors]) for p in partes])


def geojson_do_arquivo(upload):
    """Recebe o arquivo enviado e devolve o GeoJSON (texto) do contorno."""
    nome = upload.name.lower()
    conteudo = _bytes(upload)
    if nome.endswith(('.geojson', '.json')):
        return conteudo.decode('utf-8', 'replace')
    if nome.endswith('.kml'):
        return _kml_para_geojson(conteudo)
    if nome.endswith('.kmz'):
        try:
            z = zipfile.ZipFile(io.BytesIO(conteudo))
            kml = next(n for n in z.namelist() if n.lower().endswith('.kml'))
            return _kml_para_geojson(z.read(kml)[:LIMITE_ARQUIVO])
        except (zipfile.BadZipFile, StopIteration):
            raise CoordenadaInvalida('O KMZ não tem um KML válido.')
    if nome.endswith('.zip'):
        return _zip_para_geojson(conteudo)
    raise CoordenadaInvalida('Formato não aceito. Envie .zip (shapefile), .kml, .kmz ou .geojson.')
