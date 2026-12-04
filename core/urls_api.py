from django.urls import path

from .views_api import (
    AdminLoginAPIView,
    AdminLogoutAPIView,
    AdminMeAPIView,
    AdminRelatoriosAPIView,
    DesafioDetailAPIView,
    DesafioHojeAPIView,
    DesafioListCreateAPIView,
    EstatisticasPublicasAPIView,
    FilmeDetailAPIView,
    FilmeListCreateAPIView,
    GeneroListAPIView,
    PartidaCreateAPIView,
    PartidaImagemAPIView,
    PartidaTentativaCreateAPIView,
    TMDBBuscaAPIView,
    TMDBDetalheAPIView,
)

urlpatterns = [
    path("filmes", FilmeListCreateAPIView.as_view(), name="api-filmes-list"),
    path("filmes/<int:pk>", FilmeDetailAPIView.as_view(), name="api-filmes-detail"),
    path("generos", GeneroListAPIView.as_view(), name="api-generos-list"),
    path("desafio-hoje", DesafioHojeAPIView.as_view(), name="api-desafio-hoje"),
    path("partidas", PartidaCreateAPIView.as_view(), name="api-partidas-create"),
    path("partidas/<int:pk>/imagem", PartidaImagemAPIView.as_view(), name="api-partidas-imagem"),
    path("partidas/<int:pk>/tentativas", PartidaTentativaCreateAPIView.as_view(), name="api-partidas-tentativas"),
    path("estatisticas", EstatisticasPublicasAPIView.as_view(), name="api-estatisticas"),
    path("desafios", DesafioListCreateAPIView.as_view(), name="api-desafios-list"),
    path("desafios/<int:pk>", DesafioDetailAPIView.as_view(), name="api-desafios-detail"),
    path("admin/relatorios", AdminRelatoriosAPIView.as_view(), name="api-admin-relatorios"),
    path("admin/tmdb/busca", TMDBBuscaAPIView.as_view(), name="api-admin-tmdb-busca"),
    path("admin/tmdb/filmes/<int:tmdb_id>", TMDBDetalheAPIView.as_view(), name="api-admin-tmdb-detalhe"),
    path("admin/login", AdminLoginAPIView.as_view(), name="api-admin-login"),
    path("admin/logout", AdminLogoutAPIView.as_view(), name="api-admin-logout"),
    path("admin/me", AdminMeAPIView.as_view(), name="api-admin-me"),
]
