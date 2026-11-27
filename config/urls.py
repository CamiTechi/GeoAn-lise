from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from .views import HomeView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', HomeView.as_view(), name='home'),
    path('login/', auth_views.LoginView.as_view(), name='login'),
    path('sair/', auth_views.LogoutView.as_view(), name='logout'),
    path('clientes/', include('clientes.urls')),
    path('imoveis/', include('imoveis.urls')),
    path('analises/', include('analises.urls')),
    path('fontes/', include('analises.fontes_urls')),
    path('mapa/', include('mapa.urls')),
    path('consulta/', include('consulta.urls')),
]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
