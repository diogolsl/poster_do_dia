from django.views.generic import TemplateView


class JogoView(TemplateView):
    template_name = "jogo.html"


class AdminLoginView(TemplateView):
    template_name = "admin_login.html"


class AdminCatalogoView(TemplateView):
    template_name = "admin_catalogo.html"


class AdminDesafiosView(TemplateView):
    template_name = "admin_desafios.html"


class AdminRelatoriosView(TemplateView):
    template_name = "admin_relatorios.html"
