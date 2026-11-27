import io
import json
import shutil
import tempfile
import zipfile

import shapefile
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.urls import reverse
from shapely.geometry import shape

from analises.models import FonteDeDados
from clientes.models import Cliente
from imoveis.models import Imovel

MEDIA_TMP = tempfile.mkdtemp()


def retangulo(lon1, lat1, lon2, lat2):
    return [[[lon1, lat1], [lon2, lat1], [lon2, lat2], [lon1, lat2], [lon1, lat1]]]


@override_settings(MEDIA_ROOT=MEDIA_TMP)
class MapaTest(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_TMP, ignore_errors=True)

    def setUp(self):
        self.user = get_user_model().objects.create_user('ana', password='senha12345')
        cliente = Cliente.objects.create(nome='Maria', cpf_cnpj='52998224725')
        self.imovel = Imovel.objects.create(
            cliente=cliente, nome='Fazenda Ç', matricula='1', municipio='Cuiabá', uf='MT', area_ha='119',
            codigo_sigef='3f2b8c1e-7a4d-4e2b-9c6a-1d5e8f0a7b34',
            geometria=json.dumps({'type': 'Polygon', 'coordinates': retangulo(-56.10, -15.60, -56.09, -15.59)}))
        Imovel.objects.create(cliente=cliente, nome='Sem limites', matricula='2', municipio='X', uf='MT', area_ha='1')
        self.fonte = FonteDeDados.objects.create(nome='SEMA-MT', orgao='SEMA')
        camada = {'type': 'FeatureCollection', 'features': [
            {'type': 'Feature', 'properties': {'nome': 'Autorização', 'situação': 'Vigente'},
             'geometry': {'type': 'Polygon', 'coordinates': retangulo(-56.0990, -15.5990, -56.0950, -15.5960)}},
            {'type': 'Feature', 'properties': {'nome': 'Longe'},
             'geometry': {'type': 'Polygon', 'coordinates': retangulo(-56.0, -15.5, -55.99, -15.49)}}]}
        self.fonte.camada_geojson.save('sema.geojson', ContentFile(json.dumps(camada).encode()))
        self.client.force_login(self.user)

    def test_exige_login(self):  # RN-07
        self.client.logout()
        for nome, args in [('mapa', []), ('mapa_imoveis', []), ('mapa_fonte', [self.fonte.pk]), ('mapa_imovel_pdf', [self.imovel.pk])]:
            resp = self.client.get(reverse(nome, args=args))
            self.assertEqual(resp.status_code, 302, nome)

    def test_pagina_do_mapa(self):
        resp = self.client.get(reverse('mapa'))
        self.assertContains(resp, 'id="mapa"')
        self.assertContains(resp, 'SEMA-MT')

    def test_geojson_dos_imoveis_so_com_limites(self):
        dados = self.client.get(reverse('mapa_imoveis')).json()
        self.assertEqual([f['properties']['nome'] for f in dados['features']], ['Fazenda Ç'])

    def test_geojson_da_fonte_traz_id_da_feicao(self):
        dados = self.client.get(reverse('mapa_fonte', args=[self.fonte.pk])).json()
        self.assertEqual([f['properties']['_id'] for f in dados['features']], [0, 1])

    def test_fonte_ilegivel_devolve_502(self):
        self.fonte.camada_geojson.save('ruim.geojson', ContentFile(b'nao e json'))
        resp = self.client.get(reverse('mapa_fonte', args=[self.fonte.pk]))
        self.assertEqual(resp.status_code, 502)
        self.assertIn('SEMA-MT', resp.json()['erro'])

    def test_resumo_do_imovel_por_base(self):
        dados = self.client.get(reverse('mapa_imovel_resumo', args=[self.imovel.pk])).json()
        self.assertEqual(dados['nome'], 'Fazenda Ç')
        self.assertEqual(dados['bases'][0]['situacao'], 'sobreposicao')
        self.assertIn('Autorização', dados['bases'][0]['detalhe'])

    def test_pdf_do_imovel_e_da_feicao(self):
        for nome, args in [('mapa_imovel_pdf', [self.imovel.pk]), ('mapa_feicao_pdf', [self.fonte.pk, 0])]:
            resp = self.client.get(reverse(nome, args=args))
            self.assertEqual(resp['Content-Type'], 'application/pdf')
            self.assertIn('attachment', resp['Content-Disposition'])
            self.assertTrue(b''.join(resp.streaming_content).startswith(b'%PDF'))

    def test_shapefile_do_imovel_pode_ser_lido_de_volta(self):
        resp = self.client.get(reverse('mapa_imovel_shapefile', args=[self.imovel.pk]))
        z = zipfile.ZipFile(io.BytesIO(b''.join(resp.streaming_content)))
        self.assertEqual(sorted(n.split('.')[-1] for n in z.namelist()), ['cpg', 'dbf', 'prj', 'shp', 'shx'])
        r = shapefile.Reader(shp=io.BytesIO(z.read('imovel_%d.shp' % self.imovel.pk)),
                             shx=io.BytesIO(z.read('imovel_%d.shx' % self.imovel.pk)),
                             dbf=io.BytesIO(z.read('imovel_%d.dbf' % self.imovel.pk)), encoding='utf-8')
        self.assertEqual(len(r), 1)
        self.assertAlmostEqual(shape(r.shape(0).__geo_interface__).area, 0.0001, places=8)
        registro = r.record(0).as_dict()
        self.assertEqual(registro['nome'], 'Fazenda Ç')  # acento preservado (UTF-8)

    def test_shapefile_da_feicao_e_feicao_inexistente(self):
        resp = self.client.get(reverse('mapa_feicao_shapefile', args=[self.fonte.pk, 1]))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.client.get(reverse('mapa_feicao_pdf', args=[self.fonte.pk, 99])).status_code, 404)
