from django.urls import path

from . import views

urlpatterns = [
    path('', views.BuscaView.as_view(), name='consulta'),
    path('imovel/<int:pk>/', views.DossieView.as_view(), name='consulta_dossie'),
    path('imovel/<int:pk>/geojson/', views.DossieGeoJSON.as_view(), name='consulta_geojson'),
    path('imovel/<int:pk>/mapa-pdf/', views.MapaPDFView.as_view(), name='consulta_mapa_pdf'),
    path('imovel/<int:pk>/documentos/novo/', views.DocumentoNovoView.as_view(), name='consulta_doc_novo'),
    path('documento/<int:pk>/', views.DocumentoArquivoView.as_view(), name='consulta_doc_arquivo'),
    path('documento/<int:pk>/excluir/', views.DocumentoExcluirView.as_view(), name='consulta_doc_excluir'),
]
