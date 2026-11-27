from django.contrib import admin

from .models import Analise, FonteDeDados, Relatorio, ResultadoFonte


class ResultadoInline(admin.TabularInline):
    model = ResultadoFonte
    extra = 0


@admin.register(FonteDeDados)
class FonteAdmin(admin.ModelAdmin):
    list_display = ('nome', 'orgao', 'ativa')


@admin.register(Analise)
class AnaliseAdmin(admin.ModelAdmin):
    list_display = ('id', 'imovel', 'usuario', 'data_hora', 'status')
    inlines = [ResultadoInline]


admin.site.register(Relatorio)
