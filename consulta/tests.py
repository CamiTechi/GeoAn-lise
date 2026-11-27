import json
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from analises.models import FonteDeDados
from clientes.models import Cliente
from imoveis.models import Documento, Imovel

MEDIA_TMP = tempfile.mkdtemp()
PDF = b'%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF'


def retangulo(lon1, lat1, lon2, lat2):
    return [[[lon1, lat1], [lon2, lat1], [lon2, lat2], [lon1, lat2], [lon1, lat1]]]


@override_settings(MEDIA_ROOT=MEDIA_TMP)
class ConsultaTest(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_TMP, ignore_errors=True)

    def setUp(self):
        U = get_user_model()
        self.user = U.objects.create_user('ana', password='senha12345')
        self.outro = U.objects.create_user('bia', password='senha12345')
        self.admin = U.objects.create_user('adm', password='senha12345', is_staff=True)
        self.cliente = Cliente.objects.create(nome='Maria Souza', cpf_cnpj='52998224725')
        self.sem_imovel = Cliente.objects.create(nome='Pedro Lima', cpf_cnpj='11222333000181')
        self.imovel = Imovel.objects.create(
            cliente=self.cliente, nome='Fazenda Boa Vista', matricula='12345', municipio='Cuiabá', uf='MT', area_ha='119',
            numero_car='MT-12345/2015',
            geometria=json.dumps({'type': 'Polygon', 'coordinates': retangulo(-56.10, -15.60, -56.09, -15.59)}))
        fonte = FonteDeDados.objects.create(nome='SEMA-MT', orgao='SEMA')
        camada = {'type': 'FeatureCollection', 'features': [
            {'type': 'Feature', 'properties': {'nome': 'Embargo'}, 'geometry': {'type': 'Polygon', 'coordinates': retangulo(-56.0990, -15.5990, -56.0950, -15.5960)}},
            {'type': 'Feature', 'properties': {'nome': 'Longe'}, 'geometry': {'type': 'Polygon', 'coordinates': retangulo(-55.0, -14.0, -54.9, -13.9)}}]}
        fonte.camada_geojson.save('sema.geojson', ContentFile(json.dumps(camada).encode()))
        self.client.force_login(self.user)

    def buscar(self, q):
        return self.client.get(reverse('consulta'), {'q': q})

    def test_exige_login(self):  # RN-07
        self.client.logout()
        for nome, args in [('consulta', []), ('consulta_dossie', [self.imovel.pk]), ('consulta_mapa_pdf', [self.imovel.pk])]:
            self.assertEqual(self.client.get(reverse(nome, args=args)).status_code, 302, nome)

    def test_busca_por_nome_cpf_matricula_e_car(self):
        for q in ['maria', '529.982.247-25', '52998224725', '12345', 'MT-12345/2015', 'Boa Vista']:
            self.assertContains(self.buscar(q), 'Fazenda Boa Vista', msg_prefix=q)

    def test_busca_cliente_sem_imovel_e_sem_resultado(self):
        self.assertContains(self.buscar('11.222.333/0001-81'), 'Clientes sem imóvel')
        self.assertContains(self.buscar('zzzz'), 'Nada encontrado')

    def test_ficha_do_imovel(self):
        resp = self.client.get(reverse('consulta_dossie', args=[self.imovel.pk]))
        self.assertContains(resp, 'Maria Souza')
        self.assertContains(resp, 'Gerar mapa (PDF)')
        self.assertContains(resp, 'SEMA-MT')

    def test_geojson_traz_so_feicoes_proximas(self):
        dados = self.client.get(reverse('consulta_geojson', args=[self.imovel.pk])).json()
        self.assertEqual(dados['imovel']['properties']['nome'], 'Fazenda Boa Vista')
        nomes = [f['properties']['nome'] for f in dados['camadas'][0]['features']]
        self.assertEqual(nomes, ['Embargo'])                      # "Longe" fica de fora
        self.assertTrue(dados['camadas'][0]['features'][0]['properties']['_sobrepoe'])

    def test_mapa_em_pdf(self):
        resp = self.client.get(reverse('consulta_mapa_pdf', args=[self.imovel.pk]))
        self.assertEqual(resp['Content-Type'], 'application/pdf')
        self.assertTrue(b''.join(resp.streaming_content).startswith(b'%PDF'))

    def test_mapa_em_pdf_sem_limites_da_404(self):
        sem = Imovel.objects.create(cliente=self.cliente, nome='Sem', matricula='9', municipio='X', uf='MT', area_ha='1')
        self.assertEqual(self.client.get(reverse('consulta_mapa_pdf', args=[sem.pk])).status_code, 404)

    def test_anexar_abrir_e_excluir_documento(self):
        arq = SimpleUploadedFile('art.pdf', PDF, content_type='application/pdf')
        resp = self.client.post(reverse('consulta_doc_novo', args=[self.imovel.pk]),
                                {'tipo': 'art', 'titulo': 'ART 123/2026', 'arquivo': arq, 'url_origem': 'https://www.crea-mt.org.br/'}, follow=True)
        self.assertContains(resp, 'ART 123/2026')
        doc = Documento.objects.get()
        self.assertEqual(doc.enviado_por, self.user)
        resp = self.client.get(reverse('consulta_doc_arquivo', args=[doc.pk]))
        self.assertEqual(resp['Content-Type'], 'application/pdf')
        self.assertTrue(b''.join(resp.streaming_content).startswith(b'%PDF'))
        # outro usuário comum não exclui; o administrador exclui
        self.client.force_login(self.outro)
        self.client.post(reverse('consulta_doc_excluir', args=[doc.pk]))
        self.assertEqual(Documento.objects.count(), 1)
        self.client.force_login(self.admin)
        self.client.post(reverse('consulta_doc_excluir', args=[doc.pk]))
        self.assertEqual(Documento.objects.count(), 0)

    def test_recusa_arquivo_com_extensao_nao_permitida(self):
        arq = SimpleUploadedFile('virus.exe', b'MZ', content_type='application/octet-stream')
        resp = self.client.post(reverse('consulta_doc_novo', args=[self.imovel.pk]),
                                {'tipo': 'outro', 'titulo': 'x', 'arquivo': arq}, follow=True)
        self.assertContains(resp, 'Não foi possível anexar')
        self.assertEqual(Documento.objects.count(), 0)
