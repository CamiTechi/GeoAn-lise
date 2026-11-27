"""Cria dados de demonstração: usuários, fontes com camadas GeoJSON fictícias, clientes e imóveis."""
import json

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand

from analises.models import FonteDeDados
from clientes.models import Cliente
from imoveis.models import Documento, Imovel


def retangulo(lon1, lat1, lon2, lat2):
    return [[[lon1, lat1], [lon2, lat1], [lon2, lat2], [lon1, lat2], [lon1, lat1]]]


def camada(*features):
    """Cada feição é (nome, coordenadas) ou (nome, coordenadas, atributos_extras)."""
    itens = []
    for f in features:
        nome, coords = f[0], f[1]
        props = {'nome': nome, **(f[2] if len(f) > 2 else {})}
        itens.append({'type': 'Feature', 'properties': props, 'geometry': {'type': 'Polygon', 'coordinates': coords}})
    return json.dumps({'type': 'FeatureCollection', 'features': itens}, ensure_ascii=False)


def pdf_demonstracao(titulo):
    """PDF simples e fictício, só para a demonstração dos documentos."""
    import io
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setFont('Helvetica-Bold', 16); c.drawString(60, 760, titulo)
    c.setFont('Helvetica', 11)
    c.drawString(60, 730, 'Documento FICTÍCIO, gerado apenas para demonstrar o anexo de documentos no sistema.')
    c.drawString(60, 712, 'Em uso real, anexe aqui o documento oficial baixado do órgão.')
    c.showPage(); c.save()
    return buf.getvalue()


class Command(BaseCommand):
    help = 'Cria usuários, fontes de dados (com camadas fictícias), clientes e imóveis de demonstração.'

    def handle(self, *args, **opts):
        User = get_user_model()
        if not User.objects.filter(username='admin').exists():
            User.objects.create_superuser('admin', 'admin@example.com', 'admin123')
        if not User.objects.filter(username='analista').exists():
            User.objects.create_user('analista', 'analista@example.com', 'analista123')

        fontes = [
            ('CAR/SICAR', 'Serviço Florestal Brasileiro (SICAR)', 'https://www.car.gov.br/publico/imoveis/index',
             camada(('APP do córrego (demonstração)', retangulo(-56.1005, -15.5960, -56.0950, -15.5940)),
                    ('Reserva legal vizinha (demonstração)', retangulo(-56.0800, -15.6100, -56.0700, -15.6000)))),
            ('SIGEF', 'INCRA', 'https://sigef.incra.gov.br/consultar/parcelas/',
             camada(('Parcela certificada vizinha (demonstração)', retangulo(-56.0915, -15.6050, -56.0850, -15.5850)))),
            ('SEMA-MT', 'Secretaria de Estado de Meio Ambiente de Mato Grosso', 'https://www.sema.mt.gov.br/',
             camada(('Autorização de supressão vegetal (demonstração)', retangulo(-56.0990, -15.5990, -56.0950, -15.5960),
                     {'processo': 'SEMA 0000/2026 (fictício)', 'tipo': 'Autorização de supressão', 'situacao': 'Vigente'}))),
            ('RI Digital', 'Registro de Imóveis (RI Digital)', 'https://ridigital.org.br/',
             camada(('Matrícula 12345 (demonstração)', retangulo(-56.1002, -15.6002, -56.0898, -15.5898),
                     {'matricula': '12345', 'cartorio': '1º Ofício de Cuiabá (fictício)',
                      'proprietario': 'Agropecuária Exemplo Ltda', 'situacao': 'Matrícula ativa'}))),
            ('ANM', 'Agência Nacional de Mineração (antigo DNPM)', 'https://geo.anm.gov.br/portal/apps/webappviewer/index.html',
             camada(('Processo minerário 000.000/0000 (demonstração)', retangulo(-56.0500, -15.6500, -56.0400, -15.6400)))),
        ]
        for nome, orgao, url, geojson in fontes:
            fonte, criada = FonteDeDados.objects.get_or_create(nome=nome, defaults={'orgao': orgao, 'url_consulta': url})
            if criada or not fonte.camada_geojson:
                fonte.camada_geojson.save(f'{nome.split("/")[0].lower()}_demo.geojson', ContentFile(geojson.encode('utf-8')))

        c1, _ = Cliente.objects.get_or_create(cpf_cnpj='11222333000181', defaults={
            'nome': 'Agropecuária Exemplo Ltda', 'telefone': '(65) 3000-0000', 'email': 'contato@exemplo.com.br'})
        c2, _ = Cliente.objects.get_or_create(cpf_cnpj='52998224725', defaults={'nome': 'José da Silva', 'telefone': '(65) 99999-0000'})

        def poligono(lon1, lat1, lon2, lat2):
            return json.dumps({'type': 'Polygon', 'coordinates': retangulo(lon1, lat1, lon2, lat2)})

        Imovel.objects.get_or_create(matricula='12345', defaults={
            'cliente': c1, 'nome': 'Fazenda Boa Vista', 'municipio': 'Cuiabá', 'uf': 'MT', 'area_ha': '119.0000',
            'numero_car': 'MT-5103403-A1B2C3D4E5F60718293A4B5C6D7E8F90',
            'codigo_sigef': '3f2b8c1e-7a4d-4e2b-9c6a-1d5e8f0a7b34',
            'geometria': poligono(-56.1000, -15.6000, -56.0900, -15.5900)})
        Imovel.objects.get_or_create(matricula='67890', defaults={
            'cliente': c2, 'nome': 'Sítio Vizinho', 'municipio': 'Cuiabá', 'uf': 'MT', 'area_ha': '60.0000',
            'numero_car': 'MT-5103403-0F1E2D3C4B5A69788796A5B4C3D2E1F0',
            'geometria': poligono(-56.0950, -15.5960, -56.0850, -15.5900)})

        fazenda = Imovel.objects.get(matricula='12345')
        if not fazenda.documentos.exists():
            for tipo, titulo, url in [(Documento.Tipo.ART, 'ART nº 0000000/2026 (demonstração)', 'https://www.crea-mt.org.br/'),
                                      (Documento.Tipo.MATRICULA, 'Matrícula 12345 (demonstração)', 'https://ridigital.org.br/'),
                                      (Documento.Tipo.CAR, 'Recibo do CAR (demonstração)', 'https://www.car.gov.br/')]:
                doc = Documento(imovel=fazenda, tipo=tipo, titulo=titulo, url_origem=url)
                doc.arquivo.save('demonstracao.pdf', ContentFile(pdf_demonstracao(titulo)), save=False)
                doc.save()

        self.stdout.write(self.style.SUCCESS('Dados de demonstração criados.'))
        self.stdout.write('Administrador: admin / admin123    Analista: analista / analista123')
