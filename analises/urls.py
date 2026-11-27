from django.urls import path

from . import views

urlpatterns = [
    path('', views.AnaliseListView.as_view(), name='analise_list'),
    path('<int:pk>/', views.AnaliseDetailView.as_view(), name='analise_detail'),
    path('<int:pk>/relatorio/gerar/', views.GerarRelatorioView.as_view(), name='relatorio_gerar'),
    path('<int:pk>/relatorio/', views.BaixarRelatorioView.as_view(), name='relatorio_baixar'),
]
