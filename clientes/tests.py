from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from imoveis.models import Imovel

from .models import Cliente
from .validators import cnpj_valido, cpf_valido


class ValidadoresTest(TestCase):
    def test_cpf(self):
        self.assertTrue(cpf_valido('52998224725'))
        self.assertFalse(cpf_valido('52998224726'))
        self.assertFalse(cpf_valido('11111111111'))

    def test_cnpj(self):
        self.assertTrue(cnpj_valido('11222333000181'))
        self.assertFalse(cnpj_valido('11222333000182'))
        self.assertFalse(cnpj_valido('00000000000000'))


class ClienteViewsTest(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user('ana', password='senha12345')

    def test_exige_login(self):  # RN-07
        resp = self.client.get(reverse('cliente_list'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/login/', resp['Location'])

    def test_cadastrar_cliente_normaliza_cpf(self):
        self.client.force_login(self.user)
        resp = self.client.post(reverse('cliente_create'), {'nome': 'Maria', 'cpf_cnpj': '529.982.247-25', 'telefone': '', 'email': ''})
        self.assertRedirects(resp, reverse('cliente_list'))
        self.assertEqual(Cliente.objects.get().cpf_cnpj, '52998224725')

    def test_cpf_invalido_e_duplicado(self):
        self.client.force_login(self.user)
        resp = self.client.post(reverse('cliente_create'), {'nome': 'X', 'cpf_cnpj': '123.456.789-00'})
        self.assertContains(resp, 'CPF/CNPJ inválido')
        Cliente.objects.create(nome='Maria', cpf_cnpj='52998224725')
        resp = self.client.post(reverse('cliente_create'), {'nome': 'Outra', 'cpf_cnpj': '52998224725'})
        self.assertContains(resp, 'Já existe um cliente')
        self.assertEqual(Cliente.objects.count(), 1)

    def test_nao_exclui_cliente_com_imoveis(self):
        self.client.force_login(self.user)
        c = Cliente.objects.create(nome='Maria', cpf_cnpj='52998224725')
        Imovel.objects.create(cliente=c, nome='Sítio', matricula='1', municipio='Cuiabá', uf='MT', area_ha='10')
        resp = self.client.post(reverse('cliente_delete', args=[c.pk]), follow=True)
        self.assertContains(resp, 'não pode ser excluído')
        self.assertTrue(Cliente.objects.filter(pk=c.pk).exists())
