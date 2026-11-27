import json
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.urls import reverse

from clientes.models import Cliente
from imoveis.models import Imovel

from .models import Analise, FonteDeDados, ResultadoFonte
from .services import AnaliseNaoRegistrada, executar_analise, gerar_relatorio

MEDIA_TMP = tempfile.mkdtemp()
S = ResultadoFonte.Situacao


def retangulo(lon1, lat1, lon2, lat2):
    return [[[lon1, lat1], [lon2, lat1], [lon2, lat2], [lon1, lat2], [lon1, lat1]]]


def camada_json(nome, coords):
    return json.dumps({'type': 'FeatureCollection', 'features': [
        {'type': 'Feature', 'properties': {'nome': nome}, 'geometry': {'type': 'Polygon', 'coordinates': coords}}]})


@override_settings(MEDIA_ROOT=MEDIA_TMP)
class AnaliseServiceTest(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_TMP, ignore_errors=True)

    def setUp(self):
        self.user = get_user_model().objects.create_user('ana', password='senha12345')
        cliente = Cliente.objects.create(nome='Maria', cpf_cnpj='52998224725')
        self.imovel = Imovel.objects.create(
            cliente=cliente, nome='Fazenda', matricula='1', municipio='Cuiabá', uf='MT', area_ha='119',
            codigo_sigef='3f2b8c1e-7a4d-4e2b-9c6a-1d5e8f0a7b34',
            geometria=json.dumps({'type': 'Polygon', 'coordinates': retangulo(-56.10, -15.60, -56.09, -15.59)}))

    def fonte(self, nome, conteudo=None):
        f = FonteDeDados.objects.create(nome=nome, orgao=nome)
        if conteudo is not None:
            f.camada_geojson.save(f'{nome}.geojson', ContentFile(conteudo.encode()))
        return f

    def test_sobreposicao_sem_ocorrencia_e_nao_verificado(self):
        car = self.fonte('CAR', camada_json('APP', retangulo(-56.1005, -15.5960, -56.0950, -15.5940)))
        anm = self.fonte('ANM', camada_json('Processo', retangulo(-56.05, -15.65, -56.04, -15.64)))
        sigef = self.fonte('SIGEF')  # sem camada importada
        analise, indisp = executar_analise(self.imovel, self.user, [car, anm, sigef])
        res = {r.fonte.nome: r for r in analise.resultados.all()}
        self.assertEqual(res['CAR'].situacao, S.SOBREPOSICAO)
        self.assertIn('APP', res['CAR'].detalhe)
        self.assertEqual(res['ANM'].situacao, S.SEM_OCORRENCIA)
        self.assertEqual(res['SIGEF'].situacao, S.NAO_VERIFICADO)
        self.assertEqual(indisp, [])
        self.assertEqual(analise.usuario, self.user)  # RN-05
        self.assertTrue(analise.tem_pendencias)

    def test_fonte_indisponivel_nao_impede_as_demais(self):
        ruim = self.fonte('CAR', 'isto não é json')
        ok = self.fonte('ANM', camada_json('Processo', retangulo(-56.05, -15.65, -56.04, -15.64)))
        analise, indisp = executar_analise(self.imovel, self.user, [ruim, ok])
        self.assertEqual(indisp, [ruim])
        self.assertEqual(analise.resultados.get(fonte=ruim).situacao, S.INDISPONIVEL)

    def test_nenhuma_fonte_responde_nao_registra(self):
        ruim = self.fonte('CAR', 'isto não é json')
        with self.assertRaises(AnaliseNaoRegistrada):
            executar_analise(self.imovel, self.user, [ruim])
        self.assertEqual(Analise.objects.count(), 0)

    def test_sobreposicao_com_outro_imovel_cadastrado(self):
        Imovel.objects.create(
            cliente=self.imovel.cliente, nome='Vizinho', matricula='2', municipio='Cuiabá', uf='MT', area_ha='50',
            geometria=json.dumps({'type': 'Polygon', 'coordinates': retangulo(-56.095, -15.595, -56.085, -15.585)}))
        anm = self.fonte('ANM', camada_json('Processo', retangulo(-56.05, -15.65, -56.04, -15.64)))
        analise, _ = executar_analise(self.imovel, self.user, [anm])
        self.assertIn('Vizinho', analise.observacoes)

    def test_relatorio_pdf(self):
        anm = self.fonte('ANM', camada_json('Processo', retangulo(-56.05, -15.65, -56.04, -15.64)))
        analise, _ = executar_analise(self.imovel, self.user, [anm])
        rel = gerar_relatorio(analise)
        with rel.arquivo_pdf.open('rb') as f:
            self.assertTrue(f.read(5).startswith(b'%PDF'))
        gerar_relatorio(analise)  # gerar de novo substitui, sem duplicar
        self.assertEqual(analise.__class__.objects.get(pk=analise.pk).relatorio.pk, rel.pk)


@override_settings(MEDIA_ROOT=MEDIA_TMP)
class AnaliseViewsTest(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user('ana', password='senha12345')
        self.admin = User.objects.create_user('adm', password='senha12345', is_staff=True)
        cliente = Cliente.objects.create(nome='Maria', cpf_cnpj='52998224725')
        self.sem_dados = Imovel.objects.create(cliente=cliente, nome='Sem CAR', matricula='9', municipio='X', uf='MT', area_ha='1')
        self.imovel = Imovel.objects.create(cliente=cliente, nome='Com SIGEF', matricula='1', municipio='X', uf='MT', area_ha='1',
                                            codigo_sigef='3f2b8c1e-7a4d-4e2b-9c6a-1d5e8f0a7b34')
        self.fonte = FonteDeDados.objects.create(nome='SIGEF', orgao='INCRA')

    def test_imovel_sem_car_e_sigef_volta_ao_cadastro(self):
        self.client.force_login(self.user)
        resp = self.client.get(reverse('imovel_analisar', args=[self.sem_dados.pk]), follow=True)
        self.assertContains(resp, 'não tem número do CAR nem código SIGEF')

    def test_fluxo_completo_analise_e_relatorio(self):
        self.client.force_login(self.user)
        url = reverse('imovel_analisar', args=[self.imovel.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        resp = self.client.post(url, {'fontes': [self.fonte.pk]})
        analise = Analise.objects.get()
        self.assertRedirects(resp, analise.get_absolute_url())
        resp = self.client.post(reverse('relatorio_gerar', args=[analise.pk]), follow=True)
        self.assertContains(resp, 'Baixar relatório')
        resp = self.client.get(reverse('relatorio_baixar', args=[analise.pk]))
        self.assertEqual(resp['Content-Type'], 'application/pdf')
        self.assertTrue(b''.join(resp.streaming_content).startswith(b'%PDF'))

    def test_exige_selecionar_fonte(self):
        self.client.force_login(self.user)
        resp = self.client.post(reverse('imovel_analisar', args=[self.imovel.pk]), {})
        self.assertContains(resp, 'Selecione ao menos uma fonte')
        self.assertEqual(Analise.objects.count(), 0)

    def test_relatorio_inexistente_da_404(self):
        self.client.force_login(self.user)
        analise = Analise.objects.create(imovel=self.imovel, usuario=self.user)
        self.assertEqual(self.client.get(reverse('relatorio_baixar', args=[analise.pk])).status_code, 404)

    def test_fontes_somente_administrador(self):
        self.client.force_login(self.user)
        resp = self.client.get(reverse('fonte_list'), follow=True)
        self.assertContains(resp, 'Apenas administradores')
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse('fonte_list')).status_code, 200)

    def test_nao_exclui_imovel_com_analises(self):
        self.client.force_login(self.user)
        Analise.objects.create(imovel=self.imovel, usuario=self.user)
        resp = self.client.post(reverse('imovel_delete', args=[self.imovel.pk]), follow=True)
        self.assertContains(resp, 'possui análises')
        self.assertTrue(Imovel.objects.filter(pk=self.imovel.pk).exists())
