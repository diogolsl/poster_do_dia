from django.contrib import admin
from .models import DesafioDiario, Filme, Genero, Partida, Tentativa


@admin.register(Genero)
class GeneroAdmin(admin.ModelAdmin):
    list_display = ("id", "nome")
    search_fields = ("nome",)


@admin.register(Filme)
class FilmeAdmin(admin.ModelAdmin):
    list_display = ("id", "titulo", "ano_lancamento", "diretor", "tmdb_id", "ativo")
    list_filter = ("ativo", "generos")
    search_fields = ("titulo", "diretor")


@admin.register(DesafioDiario)
class DesafioDiarioAdmin(admin.ModelAdmin):
    list_display = ("id", "data_desafio", "filme", "criado_por")
    list_filter = ("data_desafio",)


@admin.register(Partida)
class PartidaAdmin(admin.ModelAdmin):
    list_display = ("id", "modo", "status", "tentativas_utilizadas", "filme_alvo", "iniciado_em")
    list_filter = ("modo", "status")


@admin.register(Tentativa)
class TentativaAdmin(admin.ModelAdmin):
    list_display = ("id", "partida", "numero", "filme_palpite", "acertou", "criado_em")
