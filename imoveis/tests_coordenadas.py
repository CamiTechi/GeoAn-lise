import io
import json
import zipfile

import shapefile
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from clientes.models import Cliente

from . import coordenadas as c
from .forms import ImovelForm
from .geo import area_ha, carregar_geometria
from .models import Imovel

QUADRADO = [(-56.10, -15.60), (-56.09, -15.60), (-56.09, -15.59), (-56.10, -15.59)]


class ConversaoTest(TestCase):
    def test_utm_bate_com_vertices_reais_de_memorial(self):
        lat, lon = c.utm_para_geo(624529, 8601514, 21)
        self.assertAlmostEqual(lat, -12.6480, places=3)
        self.assertAlmostEqual(lon, -55.8533, places=3)

    def test_graus_minutos_segundos(self):
        esperado = [(-55.4544653, -15.2125628)]
        for texto in ['-15°12\'45,226", -55°27\'16,075"', '15°12\'45.226"S 55°27\'16.075"W', "15º12'45,226'' S, 55º27'16,075'' O",
                      '15°12\'45,226" 55°27\'16,075"']:     # sem sinal e sem S/W: assume sul e oeste
            for (lon, lat), (elon, elat) in zip(c.parse_pontos(texto), esperado):
                self.assertAlmostEqual(lon, elon, places=5, msg=texto)
                self.assertAlmostEqual(lat, elat, places=5, msg=texto)

    def test_decimais_virgula_ponto_e_ordem_trocada(self):
        self.assertEqual(c.parse_pontos('-15,2125 -55,4544'), [(-55.4544, -15.2125)])
        self.assertEqual(c.parse_pontos('-15.2125, -55.4544'), [(-55.4544, -15.2125)])
        self.assertEqual(c.parse_pontos('-15,2125; -55,4544'), [(-55.4544, -15.2125)])
        self.assertEqual(c.parse_pontos('-55.4544, -15.2125'), [(-55.4544, -15.2125)])      # longitude primeiro

    def test_tabela_de_memorial_com_cabecalho_e_rotulos(self):
        texto = 'Vértice  Latitude  Longitude\nV-01  -12,6480  -55,8533\nV-02  -12,6472  -55,8531\nV-03  -12,6475  -55,8520'
        self.assertEqual(len(c.parse_pontos(texto)), 3)

    def test_utm_colado_com_separador_de_milhar(self):
        (lon, lat), = c.parse_pontos('V-01  624.529  8.601.514', fuso_utm=21)
        self.assertAlmostEqual(lat, -12.6480, places=3)

    def test_erros_claros(self):
        with self.assertRaisesRegex(c.CoordenadaInvalida, 'Linha 2'):
            c.parse_pontos('-15,2125 -55,4544\nabc 12')
        with self.assertRaisesRegex(c.CoordenadaInvalida, 'fora do Brasil'):
            c.parse_pontos('48.8566 2.3522')
        with self.assertRaisesRegex(c.CoordenadaInvalida, 'pelo menos 3'):
            c.poligono_de_pontos([(-56.1, -15.6), (-56.09, -15.6)])
        with self.assertRaisesRegex(c.CoordenadaInvalida, 'se cruza'):
            c.poligono_de_pontos([(-56.1, -15.6), (-56.09, -15.59), (-56.09, -15.6), (-56.1, -15.59)])

    def test_poligono_fecha_o_contorno(self):
        geo = json.loads(c.poligono_de_pontos(QUADRADO))
        anel = geo['coordinates'][0]
        self.assertEqual(anel[0], anel[-1])
        self.assertEqual(len(anel), 5)


def _upload(nome, conteudo):
    return SimpleUploadedFile(nome, conteudo)


class ArquivoTest(TestCase):
    KML = ('<?xml version="1.0"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark><Polygon><outerBoundaryIs><LinearRing>'
           '<coordinates>-56.10,-15.60,0 -56.09,-15.60,0 -56.09,-15.59,0 -56.10,-15.59,0 -56.10,-15.60,0</coordinates>'
           '</LinearRing></outerBoundaryIs></Polygon></Placemark></Document></kml>')

    def area(self, geojson):
        return area_ha(carregar_geometria(geojson))

    def test_kml_e_kmz(self):
        self.assertAlmostEqual(self.area(c.geojson_do_arquivo(_upload('a.kml', self.KML.encode()))), 119, delta=3)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as z:
            z.writestr('doc.kml', self.KML)
        self.assertAlmostEqual(self.area(c.geojson_do_arquivo(_upload('a.kmz', buf.getvalue()))), 119, delta=3)

    def test_kml_com_entidade_externa_e_recusado(self):
        mau = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><kml/>'
        with self.assertRaises(c.CoordenadaInvalida):
            c.geojson_do_arquivo(_upload('a.kml', mau))

    def _zip_shapefile(self, pontos, prj):
        shp, shx, dbf = io.BytesIO(), io.BytesIO(), io.BytesIO()
        w = shapefile.Writer(shp=shp, shx=shx, dbf=dbf, shapeType=shapefile.POLYGON)
        w.field('nome', 'C')
        w.poly([pontos + [pontos[0]]]); w.record('imovel'); w.close()
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as z:
            z.writestr('imovel.shp', shp.getvalue()); z.writestr('imovel.shx', shx.getvalue()); z.writestr('imovel.dbf', dbf.getvalue())
            if prj:
                z.writestr('imovel.prj', prj)
        return buf.getvalue()

    def test_shapefile_em_graus(self):
        zip_ = self._zip_shapefile([(-56.10, -15.60), (-56.10, -15.59), (-56.09, -15.59), (-56.09, -15.60)], 'GEOGCS["GCS_SIRGAS_2000"]')
        self.assertAlmostEqual(self.area(c.geojson_do_arquivo(_upload('imovel.zip', zip_))), 119, delta=3)

    def test_shapefile_em_utm_e_reprojetado(self):
        # quadrado de ~1 km no fuso 21 Sul, perto do vértice V-01 do memorial
        pts = [(624000, 8601000), (624000, 8602000), (625000, 8602000), (625000, 8601000)]
        zip_ = self._zip_shapefile(pts, 'PROJCS["SIRGAS 2000 / UTM zone 21S",GEOGCS["SIRGAS 2000"]]')
        geo = c.geojson_do_arquivo(_upload('utm.zip', zip_))
        self.assertAlmostEqual(self.area(geo), 100, delta=2)                      # 1 km x 1 km = 100 ha
        self.assertAlmostEqual(carregar_geometria(geo).centroid.x, -55.86, delta=0.05)

    def test_formato_nao_aceito(self):
        with self.assertRaisesRegex(c.CoordenadaInvalida, 'Formato não aceito'):
            c.geojson_do_arquivo(_upload('a.pdf', b'x'))


class FormularioTest(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user('ana', password='senha12345')
        self.cliente = Cliente.objects.create(nome='Maria', cpf_cnpj='52998224725')
        self.base = {'cliente': self.cliente.pk, 'nome': 'Sítio', 'matricula': '1', 'municipio': 'Cuiabá', 'uf': 'MT'}

    def test_coordenadas_coladas_viram_poligono_e_area_automatica(self):
        texto = '\n'.join(f'{lat} {lon}' for lon, lat in QUADRADO).replace('.', ',')
        form = ImovelForm({**self.base, 'coordenadas_texto': texto})
        self.assertTrue(form.is_valid(), form.errors)
        im = form.save()
        self.assertAlmostEqual(float(im.area_ha), 119, delta=3)
        self.assertIsNotNone(im.geometria_shapely())

    def test_coordenadas_em_utm_com_fuso(self):
        form = ImovelForm({**self.base, 'sistema': '21', 'coordenadas_texto': '624.000 8.601.000\n624.000 8.602.000\n625.000 8.602.000\n625.000 8.601.000'})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertAlmostEqual(float(form.save().area_ha), 100, delta=2)

    def test_arquivo_enviado(self):
        kml = ArquivoTest.KML.encode()
        form = ImovelForm({**self.base}, {'arquivo_limites': SimpleUploadedFile('i.kml', kml)})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertIsNotNone(form.save().geometria_shapely())

    def test_geojson_do_desenho_tem_prioridade_e_area_informada_vale(self):
        geo = c.poligono_de_pontos(QUADRADO)
        form = ImovelForm({**self.base, 'geometria': geo, 'area_ha': '50'})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(float(form.save().area_ha), 50.0)

    def test_sem_area_e_sem_limites_pede_um_dos_dois(self):
        form = ImovelForm(self.base)
        self.assertFalse(form.is_valid())
        self.assertIn('area_ha', form.errors)

    def test_erro_de_coordenada_aparece_no_campo(self):
        form = ImovelForm({**self.base, 'coordenadas_texto': '1 2 3'})
        self.assertFalse(form.is_valid())
        self.assertIn('coordenadas_texto', form.errors)

    def test_tela_novo_imovel_e_endpoint_ir_para_coordenada(self):
        self.client.force_login(self.user)
        resp = self.client.get(reverse('imovel_create'))
        self.assertContains(resp, 'Desenhar no mapa')
        self.assertContains(resp, 'Colar coordenadas')
        dados = self.client.get(reverse('imovel_coordenada'), {'q': '-15°12\'45,226" -55°27\'16,075"'}).json()
        self.assertAlmostEqual(dados['lat'], -15.2125628, places=5)
        self.assertEqual(self.client.get(reverse('imovel_coordenada'), {'q': 'xx 1'}).status_code, 400)
