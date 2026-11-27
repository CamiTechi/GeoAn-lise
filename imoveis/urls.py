from django.urls import path

from analises.views import AnalisarImovelView

from . import views

urlpatterns = [
    path('', views.ImovelListView.as_view(), name='imovel_list'),
    path('api/coordenada/', views.CoordenadaView.as_view(), name='imovel_coordenada'),
    path('novo/', views.ImovelCreateView.as_view(), name='imovel_create'),
    path('<int:pk>/', views.ImovelDetailView.as_view(), name='imovel_detail'),
    path('<int:pk>/editar/', views.ImovelUpdateView.as_view(), name='imovel_update'),
    path('<int:pk>/excluir/', views.ImovelDeleteView.as_view(), name='imovel_delete'),
    path('<int:pk>/analisar/', AnalisarImovelView.as_view(), name='imovel_analisar'),
]
