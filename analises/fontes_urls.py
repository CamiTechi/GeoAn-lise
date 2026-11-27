from django.urls import path

from . import views

urlpatterns = [
    path('', views.FonteListView.as_view(), name='fonte_list'),
    path('nova/', views.FonteCreateView.as_view(), name='fonte_create'),
    path('<int:pk>/editar/', views.FonteUpdateView.as_view(), name='fonte_update'),
    path('<int:pk>/excluir/', views.FonteDeleteView.as_view(), name='fonte_delete'),
]
