# GeoAnálise

Sistema web (Django) para cadastrar clientes e imóveis rurais, cruzar o imóvel com camadas públicas
(CAR/SICAR/SIMCAR, SIGEF/INCRA, ANM) e gerar um relatório da análise em PDF.
Trabalho final de Programação WEB.

## Como rodar

Requisitos: Python 3.10 ou superior.

```bash
# 1. criar e ativar o ambiente virtual
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 2. instalar as dependências
pip install -r requirements.txt

# 3. criar o banco de dados
python manage.py migrate

# 4. (opcional) carregar dados de demonstração: usuários, fontes com camadas fictícias, clientes e imóveis
python manage.py seed_demo

# 5. subir o servidor
python manage.py runserver
```

Abra http://127.0.0.1:8000/ e entre com um dos usuários de demonstração:

| Perfil | Usuário | Senha |
|---|---|---|
| Administrador (gerencia as fontes de dados) | `admin` | `admin123` |
| Analista | `analista` | `analista123` |

> Esses usuários são só para demonstração local. Para criar o seu: `python manage.py createsuperuser`.
> O painel `/admin/` do Django também está disponível para o administrador.

Para rodar os testes automatizados: `python manage.py test`

## Informar os limites do imóvel de forma fácil (novo)

Na tela **Novo imóvel** (e ao editar), a seção "Limites do imóvel" tem 4 abas. Use a que for mais fácil:

- **Desenhar no mapa:** digite uma coordenada em "Ir para" (decimal ou graus-minutos-segundos), o mapa vai até lá e você clica
  ao longo do contorno. A área é calculada sozinha.
- **Colar coordenadas:** uma linha por vértice. Aceita graus decimais (`-15,2125 -55,4544`), graus-minutos-segundos
  (`15°12'45,226"S 55°27'16,075"W`) e a tabela do memorial (`V-01  -12,6480  -55,8533`). Para coordenadas em metros
  (E e N), escolha o fuso UTM em "Formato das coordenadas". Se vier sem sinal e sem S/W, o sistema assume sul e oeste.
- **Enviar arquivo:** shapefile (.zip), KML, KMZ ou GeoJSON. Shapefile em UTM é convertido para graus.
- **GeoJSON (avançado):** o texto do polígono, usado pelas outras abas.

Se a área ficar em branco, o sistema calcula pelo desenho. A conversão de coordenadas está em `imoveis/coordenadas.py`.

## Consulta e ficha do imóvel (novo)

No menu **Consulta** (ou na caixa da página inicial) você pesquisa por **nome do cliente, CPF/CNPJ, matrícula,
número do CAR, código SIGEF ou município**. Ao abrir a ficha do imóvel você vê:

- os dados do cliente e do imóvel;
- o **mapa** com o imóvel e as bases ao redor (ligar e desligar camadas, clicar para ver os atributos);
- a **situação do imóvel em cada base**;
- os **documentos oficiais anexados** (ART, matrícula, recibo do CAR, certidão do SIGEF, SEMA...), que podem ser abertos
  e baixados;
- o botão **Gerar mapa (PDF)**, com o desenho do imóvel, as bases ao redor, legenda, escala e norte, além dos botões de
  PDF da propriedade e shapefile.

Os documentos oficiais são **anexados pelo analista** (baixados no site de cada órgão); o sistema não os busca sozinho.
Quem anexou ou um administrador pode excluir. Formatos aceitos: PDF, PNG e JPG, até 15 MB. Depois de atualizar o código,
rode `python manage.py migrate` (nova tabela de documentos).

## Mapa das bases

No menu **Mapa** ficam os imóveis cadastrados (em amarelo) e uma camada para cada base ativa
(ANM, CAR/SICAR, RI Digital, SEMA-MT, SIGEF). Você liga e desliga as camadas no painel da esquerda.

- Clicar em um **imóvel** abre, à direita, os dados dele e a **situação em cada base**, com os botões
  **PDF da propriedade** (documentação) e **Shapefile (.zip)**.
- Clicar em uma **feição** de uma base (por exemplo, uma matrícula do RI Digital) mostra os atributos dela, com
  **PDF da feição** e **Shapefile (.zip)**.
- O fundo é o satélite da Esri (ou o mapa de ruas, no botão de camadas). **Os mapas de fundo precisam de internet**;
  o Leaflet (biblioteca do mapa) já vem dentro do projeto.
- Código: app `mapa/` (views.py = dados e downloads, shp.py = shapefile, fichas.py = PDFs) e
  `static/mapa/mapa.js` (comportamento do mapa).

## Como usar (roteiro de demonstração)

1. Entre como `analista`.
2. Veja **Clientes** e **Imóveis** (cadastrar, buscar, editar e excluir).
3. Abra o imóvel **Fazenda Boa Vista** e clique em **Analisar imóvel**.
4. Marque as fontes (CAR/SICAR, SIGEF, ANM) e execute. O sistema cruza os limites do imóvel com as camadas
   de cada fonte e também com os outros imóveis cadastrados.
5. Na tela da análise, clique em **Gerar relatório** e depois **Baixar relatório (PDF)**.
6. Em **Análises** fica o histórico. Como `admin`, o menu **Fontes de dados** permite importar a camada
   GeoJSON de cada órgão.

## Estrutura

```
config/      configurações, urls e página inicial
clientes/    Cliente (cadastro, validação de CPF/CNPJ)
imoveis/     Imovel (cadastro, validação de CAR/SIGEF/GeoJSON), funções geográficas (geo.py)
analises/    FonteDeDados, Analise, ResultadoFonte, Relatorio
             services.py = regras: consulta às fontes, cruzamento e PDF
templates/   telas (HTML)      static/css/   estilo
```

## Ligação com os documentos do cenário

| Documento | No código |
|---|---|
| RF001 Manter clientes | app `clientes` |
| RF002 Manter imóveis | app `imoveis` |
| RF003 Manter fontes de dados | `analises` (menu "Fontes de dados", só administrador) |
| RF004 Analisar imóvel / Caso de uso 2 | `analises/services.py` → `executar_analise` |
| RF005 Histórico de análises | tela "Análises" |
| Mapa, PDF e shapefile por imóvel e por feição | app `mapa` |
| RF006 Gerar relatório / Caso de uso 3 | `analises/services.py` → `gerar_relatorio` |
| RF007 Autenticar usuários | login do Django; perfil administrador = `is_staff` |
| Caso de uso 1 Cadastrar imóvel | app `imoveis` |
| RN-01 a RN-07 | validações em `clientes/validators.py`, `imoveis/validators.py`, `imoveis/models.py`, `analises/services.py` e `LoginRequiredMixin` |

## Como a análise funciona (e seus limites)

Os órgãos nem sempre oferecem consulta automática aberta. Por isso, cada **Fonte de dados** guarda uma
**camada GeoJSON importada** (arquivo público baixado do órgão e convertido para GeoJSON, em longitude/latitude).
Na análise, o sistema compara o polígono do imóvel com as feições da camada usando a biblioteca Shapely e informa
as áreas sobrepostas em hectares. Pontos importantes:

- Fonte **sem camada importada** aparece como "Não verificado", com o link do portal do órgão.
- Se uma camada não puder ser lida, a fonte fica "indisponível" e a análise segue com as demais. Se nenhuma
  responder, nada é registrado.
- A área em hectares é uma **aproximação** para coordenadas em graus (boa para imóveis pequenos e médios).
- As camadas de demonstração são **fictícias**. O relatório não substitui a consulta oficial nos órgãos.
- O número do CAR aceita vários formatos (o padrão nacional e também números menores ou estaduais); o código SIGEF
  segue o formato UUID. As regras podem ser ajustadas em `imoveis/validators.py`.

## Ideias para evoluir

Consulta em tempo real por serviços WMS/WFS dos órgãos, PostGIS/GeoDjango,
acesso do cliente final ao próprio relatório.
