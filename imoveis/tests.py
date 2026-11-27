import json

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from clientes.models import Cliente

from .geo import GeometriaInvalida, area_ha, carregar_geometria
from .models import Imovel

CAR = 'MT-5103403-A1B2C3D4E5F60718293A4B5C6D7E8F90'
SIGEF = '3f2b8c1e-7a4d-4e2b-9c6a-1d5e8f0a7b34'
POLIGONO = json.dumps({'type': 'Polygon', 'coordinates': [[[-56.1, -15.6], [-56.09, -15.6], [-56.09, -15.59], [-56.1, -15.59], [-56.1, -15.6]]]})


class GeoTest(TestCase):
    def test_carrega_e_calcula_area(self):
        geom = carregar_geometria(POLIGONO)
        self.assertAlmostEqual(area_ha(geom), 119, delta=3)  # ~0,01° x 0,01° ≈ 119 ha

    def test_geojson_invalido(self):
        for texto in ('nao e json', '{"type": "Point", "coordinates": [1, 2]}', '[]'):
            with self.assertRaises(GeometriaInvalida):
                carregar_geometria(texto)


class ImovelFormTest(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user('ana', password='senha12345')
        self.cliente = Cliente.objects.create(nome='Maria', cpf_cnpj='52998224725')
        self.client.force_login(self.user)
        self.dados = {'cliente': self.cliente.pk, 'nome': 'Sítio', 'matricula': '1', 'municipio': 'Cuiabá', 'uf': 'MT',
                      'area_ha': '10', 'numero_car': CAR.lower(), 'codigo_sigef': SIGEF.upper(), 'geometria': POLIGONO}

    def test_cadastro_valido_normaliza_car_e_sigef(self):
        resp = self.client.post(reverse('imovel_create'), self.dados)
        self.assertEqual(resp.status_code, 302)
        im = Imovel.objects.get()
        self.assertEqual(im.numero_car, CAR)
        self.assertEqual(im.codigo_sigef, SIGEF)

    def test_regras_de_negocio(self):
        casos = {'numero_car': ('!!', 'Número do CAR inválido'), 'codigo_sigef': ('abc', 'formato inválido'),
                 'area_ha': ('0', 'maior que zero'), 'geometria': ('{"type": "Point", "coordinates": [1, 2]}', 'Polygon')}
        for campo, (valor, msg) in casos.items():
            dados = dict(self.dados, **{campo: valor})
            resp = self.client.post(reverse('imovel_create'), dados)
            self.assertContains(resp, msg)
        self.assertEqual(Imovel.objects.count(), 0)

    def test_car_aceita_numeros_menores_e_estaduais(self):
        for n, car in enumerate(['MT-12345/2015', 'MT123456', 'PA-1500107-0001', 'mt-5103403-abc']):
            resp = self.client.post(reverse('imovel_create'), dict(self.dados, numero_car=car, matricula=str(n + 10), codigo_sigef=''))
            self.assertEqual(resp.status_code, 302, car)
        self.assertEqual(Imovel.objects.count(), 4)
        self.assertEqual(Imovel.objects.get(matricula='13').numero_car, 'MT-5103403-ABC')  # normalizado em maiúsculas

    def test_car_unico(self):
        self.client.post(reverse('imovel_create'), self.dados)
        resp = self.client.post(reverse('imovel_create'), dict(self.dados, matricula='2'))
        self.assertEqual(Imovel.objects.count(), 1)
        self.assertEqual(resp.status_code, 200)

    def test_detalhe_mostra_contorno(self):
        self.client.post(reverse('imovel_create'), self.dados)
        resp = self.client.get(reverse('imovel_detail', args=[Imovel.objects.get().pk]))
        self.assertContains(resp, '<polygon')
