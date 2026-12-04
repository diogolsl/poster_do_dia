from django.urls import path

from .views_web import (
    AdminCatalogoView,
    AdminDesafiosView,
    AdminLoginView,
    AdminRelatoriosView,
    JogoView,
)

urlpatterns = [
    path("", JogoView.as_view(), name="web-jogo"),
    path("admin-painel/login/", AdminLoginView.as_view(), name="web-admin-login"),
    path("admin-painel/catalogo/", AdminCatalogoView.as_view(), name="web-admin-catalogo"),
    path("admin-painel/desafios/", AdminDesafiosView.as_view(), name="web-admin-desafios"),
    path("admin-painel/relatorios/", AdminRelatoriosView.as_view(), name="web-admin-relatorios"),
]
