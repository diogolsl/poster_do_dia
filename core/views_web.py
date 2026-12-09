from urllib.parse import urlencode
from uuid import UUID, uuid4

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View

from .forms import AdminLoginForm, DesafioDiarioForm, FilmeForm
from .models import DesafioDiario, Filme, Genero, Partida
from .services.jogo import (
    JogoError,
    autenticar_admin,
    calcular_estatisticas_jogador,
    desativar_filme,
    excluir_desafio,
    filtrar_filmes,
    iniciar_ou_retomar_partida,
    registrar_tentativa,
)
from .services.relatorios import (
    calcular_resumo_partidas,
    filtrar_partidas_finalizadas,
    gerar_relatorio_admin,
)
from .services.tmdb import TMDBError, get_movie_details, search_movies


def _obter_jogador_uuid(request) -> UUID:
    raw = request.session.get("jogador_uuid")
    if raw:
        try:
            return UUID(str(raw))
        except ValueError:
            pass
    uid = uuid4()
    request.session["jogador_uuid"] = str(uid)
    return uid


def _parse_int(raw: str | None) -> int | None:
    val = (raw or "").strip()
    return int(val) if val.isdigit() else None


class AdminRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    login_url = "/admin-painel/login/"

    def test_func(self):
        return self.request.user.is_staff

    def handle_no_permission(self):
        if self.request.user.is_authenticated:
            messages.error(self.request, "Usuário sem permissão de administrador.")
            logout(self.request)
        return redirect(f"{self.login_url}?{urlencode({'next': self.request.get_full_path()})}")


class JogoView(View):
    template_name = "jogo.html"

    def _carregar_partida(self, request, jogador_uuid: UUID, modo: str) -> Partida:
        if modo == Partida.MODO_ALEATORIO:
            partida_id = request.session.get("partida_aleatoria_id")
            if partida_id:
                existente = (
                    Partida.objects.select_related("filme_alvo", "desafio_diario")
                    .filter(
                        pk=partida_id,
                        jogador_uuid=jogador_uuid,
                        modo=Partida.MODO_ALEATORIO,
                    )
                    .first()
                )
                if existente:
                    return existente
            partida, _ = iniciar_ou_retomar_partida(jogador_uuid, Partida.MODO_ALEATORIO)
            request.session["partida_aleatoria_id"] = partida.id
            return partida

        partida, _ = iniciar_ou_retomar_partida(jogador_uuid, Partida.MODO_DIARIO)
        return partida

    def get(self, request):
        jogador_uuid = _obter_jogador_uuid(request)
        modo = request.session.get("jogo_modo", Partida.MODO_DIARIO)
        if modo not in (Partida.MODO_DIARIO, Partida.MODO_ALEATORIO):
            modo = Partida.MODO_DIARIO

        partida = None
        jogo_erro = ""
        try:
            partida = self._carregar_partida(request, jogador_uuid, modo)
        except JogoError as exc:
            jogo_erro = exc.message

        tentativas = []
        partida_finalizada = False
        filme_revelado = None
        filme_revelado_generos = ""
        imagem_url = ""
        tentativa_atual = 1

        if partida:
            tentativas = list(
                partida.tentativas.select_related("filme_palpite").order_by("numero")
            )
            tentativa_atual = min(6, (partida.tentativas_utilizadas or 0) + 1)
            partida_finalizada = partida.status in (
                Partida.STATUS_VITORIA,
                Partida.STATUS_DERROTA,
            )
            imagem_url = (
                f"/api/v1/partidas/{partida.id}/imagem"
                f"?jogador_uuid={jogador_uuid}&v={partida.partes_reveladas}&p={partida.id}"
            )
            if partida_finalizada:
                filme_revelado = partida.filme_alvo
                filme_revelado_generos = (
                    ", ".join(sorted(filme_revelado.generos.values_list("nome", flat=True)))
                    or "-"
                )

        qs_globais, _, _ = filtrar_partidas_finalizadas()
        stats_globais = calcular_resumo_partidas(qs_globais)

        context = {
            "modo": modo,
            "partida": partida,
            "jogo_erro": jogo_erro,
            "tentativas": tentativas,
            "tentativa_atual": tentativa_atual,
            "partida_finalizada": partida_finalizada,
            "filme_revelado": filme_revelado,
            "filme_revelado_generos": filme_revelado_generos,
            "imagem_url": imagem_url,
            "generos": Genero.objects.all().order_by("nome"),
            "stats_jogador": calcular_estatisticas_jogador(jogador_uuid),
            "stats_globais": stats_globais,
        }
        return render(request, self.template_name, context)

    def post(self, request):
        jogador_uuid = _obter_jogador_uuid(request)
        acao = (request.POST.get("acao") or "").strip()

        if acao == "modo_diario":
            request.session["jogo_modo"] = Partida.MODO_DIARIO
            return redirect("web-jogo")

        if acao == "nova_aleatoria":
            request.session["jogo_modo"] = Partida.MODO_ALEATORIO
            try:
                partida, _ = iniciar_ou_retomar_partida(
                    jogador_uuid, Partida.MODO_ALEATORIO
                )
                request.session["partida_aleatoria_id"] = partida.id
            except JogoError as exc:
                messages.error(request, exc.message)
            return redirect("web-jogo")

        if acao == "palpite":
            partida_id = _parse_int(request.POST.get("partida_id"))
            filme_id = _parse_int(request.POST.get("filme_id"))
            if not partida_id or not filme_id:
                messages.error(
                    request, "Selecione um filme da lista antes de confirmar o palpite."
                )
                return redirect("web-jogo")

            try:
                partida, tentativa = registrar_tentativa(
                    partida_id=partida_id,
                    filme_id=filme_id,
                    jogador_uuid=jogador_uuid,
                )
                if (
                    not tentativa.acertou
                    and partida.status == Partida.STATUS_EM_ANDAMENTO
                ):
                    messages.info(
                        request,
                        f'Ainda não! "{tentativa.filme_palpite.titulo}" não é o filme. '
                        "Mais 1/6 do pôster foi revelado.",
                    )
            except JogoError as exc:
                messages.error(request, exc.message)

        return redirect("web-jogo")


class AdminLoginView(View):
    template_name = "admin_login.html"

    def get(self, request):
        if request.user.is_authenticated and request.user.is_staff:
            return redirect("web-admin-catalogo")
        return render(
            request,
            self.template_name,
            {"form": AdminLoginForm(), "next": request.GET.get("next", "")},
        )

    def post(self, request):
        form = AdminLoginForm(request.POST)
        next_url = (request.POST.get("next") or request.GET.get("next") or "").strip()

        if form.is_valid():
            try:
                user = autenticar_admin(
                    request,
                    form.cleaned_data["username"],
                    form.cleaned_data["password"],
                )
            except JogoError as exc:
                messages.error(request, exc.message)
            else:
                login(request, user)
                if next_url and url_has_allowed_host_and_scheme(
                    next_url, allowed_hosts={request.get_host()}
                ):
                    return redirect(next_url)
                return redirect("web-admin-catalogo")

        return render(request, self.template_name, {"form": form, "next": next_url})


class AdminLogoutView(View):
    def post(self, request):
        logout(request)
        return redirect("web-admin-login")


class AdminCatalogoView(AdminRequiredMixin, View):
    template_name = "admin_catalogo.html"

    def _filtros_atuais(self, params, prefix: str = "") -> dict:
        return {
            "titulo": (params.get(f"{prefix}titulo") or "").strip(),
            "genero": (params.get(f"{prefix}genero") or "").strip(),
            "ano": (params.get(f"{prefix}ano") or "").strip(),
            "diretor": (params.get(f"{prefix}diretor") or "").strip(),
        }

    def _querystring(self, filtros: dict, **extra) -> str:
        dados = {k: v for k, v in filtros.items() if v}
        for k, v in extra.items():
            if v not in (None, ""):
                dados[k] = v
        return urlencode(dados)

    def _render_pagina(
        self,
        request,
        *,
        filtros: dict,
        pagina_num: int,
        form: FilmeForm | None = None,
        mostrar_form: bool = False,
        filme_editando: Filme | None = None,
        tmdb_query: str = "",
        tmdb_status: str = "",
        tmdb_resultados: list | None = None,
    ):
        try:
            qs = filtrar_filmes(
                titulo=filtros["titulo"],
                genero=filtros["genero"],
                diretor=filtros["diretor"],
                ano_raw=filtros["ano"],
                incluir_inativos=True,
            )
        except JogoError as exc:
            messages.error(request, exc.message)
            qs = Filme.objects.prefetch_related("generos").all().order_by("id")

        paginator = Paginator(qs, 10)
        page_obj = paginator.get_page(pagina_num)

        context = {
            "page_obj": page_obj,
            "filtros": filtros,
            "filtros_qs": self._querystring(filtros),
            "pagina_atual": page_obj.number,
            "form": form or FilmeForm(),
            "mostrar_form": mostrar_form,
            "filme_editando": filme_editando,
            "tmdb_query": tmdb_query,
            "tmdb_status": tmdb_status,
            "tmdb_resultados": tmdb_resultados or [],
        }
        return render(request, self.template_name, context)

    def get(self, request):
        filtros = self._filtros_atuais(request.GET)
        pagina_num = _parse_int(request.GET.get("pagina")) or 1

        editar_id = _parse_int(request.GET.get("editar"))
        filme_editando = get_object_or_404(Filme, pk=editar_id) if editar_id else None
        mostrar_form = bool(filme_editando or request.GET.get("novo") == "1")

        tmdb_query = (request.GET.get("tmdb_query") or "").strip()
        tmdb_import = _parse_int(request.GET.get("tmdb_import"))
        tmdb_status = ""
        tmdb_resultados = []
        initial_tmdb = None

        if tmdb_import:
            mostrar_form = True
            try:
                d = get_movie_details(tmdb_import)
                initial_tmdb = {
                    "tmdb_id": d.get("tmdb_id"),
                    "titulo": d.get("titulo") or "",
                    "ano_lancamento": d.get("ano_lancamento"),
                    "diretor": d.get("diretor") or "",
                    "generos_texto": ", ".join(d.get("generos") or []),
                    "poster_url": d.get("poster_url") or "",
                    "sinopse": d.get("sinopse") or "",
                    "ativo": filme_editando.ativo if filme_editando else True,
                }
                tmdb_status = (
                    "Dados importados com sucesso. Revise as informações antes de salvar."
                )
            except TMDBError as exc:
                tmdb_status = exc.message
        elif "tmdb_query" in request.GET:
            mostrar_form = True
            if not tmdb_query:
                tmdb_status = "Digite um título para buscar na TMDB."
            else:
                try:
                    tmdb_resultados = search_movies(tmdb_query)
                    if not tmdb_resultados:
                        tmdb_status = (
                            "Nenhum filme encontrado na API externa com esse título."
                        )
                    else:
                        tmdb_status = (
                            "Resultados encontrados. Selecione o filme correto para importar."
                        )
                except TMDBError as exc:
                    tmdb_status = exc.message

        form = FilmeForm(instance=filme_editando, initial=initial_tmdb)
        return self._render_pagina(
            request,
            filtros=filtros,
            pagina_num=pagina_num,
            form=form,
            mostrar_form=mostrar_form,
            filme_editando=filme_editando,
            tmdb_query=tmdb_query,
            tmdb_status=tmdb_status,
            tmdb_resultados=tmdb_resultados,
        )

    def post(self, request):
        filtros = self._filtros_atuais(request.POST, prefix="filtro_")
        pagina_num = _parse_int(request.POST.get("pagina")) or 1
        acao = (request.POST.get("acao") or "").strip()

        qs_redirect = self._querystring(filtros, pagina=pagina_num)
        base_url = reverse("web-admin-catalogo")
        redirect_url = f"{base_url}?{qs_redirect}" if qs_redirect else base_url

        if acao == "excluir":
            filme_id = _parse_int(request.POST.get("filme_id"))
            if filme_id:
                filme = get_object_or_404(Filme, pk=filme_id)
                try:
                    desativar_filme(filme)
                    messages.success(request, "Filme excluído com sucesso!")
                except JogoError as exc:
                    messages.error(request, exc.message)
            return redirect(redirect_url)

        if acao == "salvar":
            filme_id = _parse_int(request.POST.get("filme_id"))
            filme_editando = get_object_or_404(Filme, pk=filme_id) if filme_id else None
            form = FilmeForm(request.POST, instance=filme_editando)
            if form.is_valid():
                form.save()
                messages.success(request, "Filme salvo com sucesso!")
                return redirect(redirect_url)

            detalhes = "; ".join(
                f"{campo}: {', '.join(erros)}" for campo, erros in form.errors.items()
            )
            messages.error(request, f"Parâmetros inválidos — {detalhes}")
            return self._render_pagina(
                request,
                filtros=filtros,
                pagina_num=pagina_num,
                form=form,
                mostrar_form=True,
                filme_editando=filme_editando,
            )

        return redirect(redirect_url)


class AdminDesafiosView(AdminRequiredMixin, View):
    template_name = "admin_desafios.html"

    def _render(self, request, form: DesafioDiarioForm, desafio_editando=None):
        desafios = DesafioDiario.objects.select_related("filme").all().order_by(
            "-data_desafio"
        )
        return render(
            request,
            self.template_name,
            {
                "form": form,
                "desafio_editando": desafio_editando,
                "desafios": desafios,
            },
        )

    def get(self, request):
        editar_id = _parse_int(request.GET.get("editar"))
        desafio_editando = (
            get_object_or_404(DesafioDiario, pk=editar_id) if editar_id else None
        )
        form = DesafioDiarioForm(instance=desafio_editando)
        return self._render(request, form, desafio_editando)

    def post(self, request):
        acao = (request.POST.get("acao") or "").strip()

        if acao == "excluir":
            desafio_id = _parse_int(request.POST.get("desafio_id"))
            if desafio_id:
                desafio = get_object_or_404(DesafioDiario, pk=desafio_id)
                try:
                    excluir_desafio(desafio)
                    messages.success(request, "Agendamento removido com sucesso!")
                except JogoError as exc:
                    messages.error(request, exc.message)
            return redirect("web-admin-desafios")

        if acao == "salvar":
            desafio_id = _parse_int(request.POST.get("desafio_id"))
            desafio_editando = (
                get_object_or_404(DesafioDiario, pk=desafio_id) if desafio_id else None
            )
            form = DesafioDiarioForm(request.POST, instance=desafio_editando)
            if form.is_valid():
                desafio = form.save(commit=False)
                if not desafio_editando:
                    desafio.criado_por = request.user
                desafio.save()
                messages.success(request, "Desafio agendado com sucesso!")
                return redirect("web-admin-desafios")

            detalhes = "; ".join(
                f"{', '.join(erros)}" for erros in form.errors.values()
            )
            messages.error(request, detalhes or "Verifique os campos do agendamento.")
            return self._render(request, form, desafio_editando)

        return redirect("web-admin-desafios")


class AdminRelatoriosView(AdminRequiredMixin, View):
    template_name = "admin_relatorios.html"

    def get(self, request):
        data_de = (request.GET.get("data_de") or "").strip()
        data_ate = (request.GET.get("data_ate") or "").strip()
        resultado = (request.GET.get("resultado") or "").strip().upper()
        filme_id = (request.GET.get("filme_id") or "").strip()

        relatorio = None
        distribuicao_barras = []
        sem_dados = False

        try:
            relatorio = gerar_relatorio_admin(
                data_de_raw=data_de,
                data_ate_raw=data_ate,
                resultado_raw=resultado,
                filme_id_raw=filme_id,
            )
            if relatorio["total_partidas_finalizadas"] == 0:
                sem_dados = True
            else:
                dist = relatorio["distribuicao_tentativas"]
                max_val = max(1, *dist.values())
                distribuicao_barras = [
                    {
                        "tentativas": i,
                        "qtd": dist.get(str(i), 0),
                        "pct": round((dist.get(str(i), 0) / max_val) * 100),
                    }
                    for i in range(1, 7)
                ]
        except JogoError as exc:
            messages.error(request, exc.message)

        context = {
            "relatorio": relatorio,
            "sem_dados": sem_dados,
            "distribuicao_barras": distribuicao_barras,
            "filmes": Filme.objects.all().order_by("titulo"),
            "filtros": {
                "data_de": data_de,
                "data_ate": data_ate,
                "resultado": resultado,
                "filme_id": filme_id,
            },
        }
        return render(request, self.template_name, context)
