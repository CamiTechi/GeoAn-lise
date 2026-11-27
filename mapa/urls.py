from django.urls import path

from . import views

urlpatterns = [
    path('', views.MapaView.as_view(), name='mapa'),
    path('api/imoveis/', views.ImoveisGeoJSON.as_view(), name='mapa_imoveis'),
    path('api/fonte/<int:pk>/', views.FonteGeoJSON.as_view(), name='mapa_fonte'),
    path('imovel/<int:pk>/resumo/', views.ImovelResumo.as_view(), name='mapa_imovel_resumo'),
    path('imovel/<int:pk>/pdf/', views.ImovelPDF.as_view(), name='mapa_imovel_pdf'),
    path('imovel/<int:pk>/shapefile/', views.ImovelShapefile.as_view(), name='mapa_imovel_shapefile'),
    path('fonte/<int:pk>/feicao/<int:indice>/pdf/', views.FeicaoPDF.as_view(), name='mapa_feicao_pdf'),
    path('fonte/<int:pk>/feicao/<int:indice>/shapefile/', views.FeicaoShapefile.as_view(), name='mapa_feicao_shapefile'),
]
