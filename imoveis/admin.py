from django.contrib import admin

from .models import Documento, Imovel


@admin.register(Imovel)
class ImovelAdmin(admin.ModelAdmin):
    list_display = ('nome', 'matricula', 'cliente', 'municipio', 'uf', 'area_ha')
    search_fields = ('nome', 'matricula', 'numero_car', 'cliente__nome')
    list_filter = ('uf',)


@admin.register(Documento)
class DocumentoAdmin(admin.ModelAdmin):
    list_display = ('titulo', 'tipo', 'imovel', 'data_documento', 'enviado_em')
    list_filter = ('tipo',)
    search_fields = ('titulo', 'imovel__nome', 'imovel__matricula')
