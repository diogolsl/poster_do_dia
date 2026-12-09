from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .exceptions import ConflictError
from .models import DesafioDiario, Filme, Genero, Partida
from .pagination import ContratoPagination
from .permissions import IsAdminStaff
from .serializers import (
    AdminLoginSerializer,
    DesafioDiarioSerializer,
    DesafioHojeSerializer,
    FilmeResumoSerializer,
    FilmeSerializer,
    GeneroSerializer,
    PartidaCreateSerializer,
    TentativaCreateSerializer,
)
from .services.jogo import (
    JogoError,
    autenticar_admin,
    desativar_filme,
    excluir_desafio,
    filtrar_filmes,
    iniciar_ou_retomar_partida,
    obter_desafio_hoje,
    registrar_tentativa,
)
from .services.poster import render_masked_poster
from .services.relatorios import (
    calcular_resumo_partidas,
    filtrar_partidas_finalizadas,
    gerar_relatorio_admin,
    parse_date_param,
)
from .services.tmdb import TMDBError, get_movie_details, search_movies


def _is_staff(request) -> bool:
    return bool(request.user and request.user.is_authenticated and request.user.is_staff)


def _handle_jogo_error(exc: JogoError) -> Response:
    if exc.status_code == status.HTTP_400_BAD_REQUEST and exc.field:
        raise ValidationError({exc.field: exc.message})
    if exc.status_code == status.HTTP_409_CONFLICT:
        raise ConflictError(exc.message)
    return Response(
        {"error": exc.message, "code": exc.status_code},
        status=exc.status_code,
    )


def _serialize_admin_user(user) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "nome": user.get_full_name() or user.username,
        "email": user.email,
    }


def _serialize_partida(partida: Partida) -> dict:
    tentativas_list = [
        {
            "numero": t.numero,
            "filme_id": t.filme_palpite_id,
            "titulo": t.filme_palpite.titulo,
            "ano_lancamento": t.filme_palpite.ano_lancamento,
            "acertou": t.acertou,
        }
        for t in partida.tentativas.select_related("filme_palpite").order_by("numero")
    ]

    payload = {
        "partida_id": partida.id,
        "modo": partida.modo,
        "data_desafio": (
            partida.desafio_diario.data_desafio.isoformat()
            if partida.desafio_diario
            else None
        ),
        "status_partida": partida.status,
        "tentativas_utilizadas": partida.tentativas_utilizadas,
        "tentativas_maximas": 6,
        "partes_reveladas": partida.partes_reveladas,
        "imagem_revelacao_endpoint": f"/api/v1/partidas/{partida.id}/imagem",
        "tentativas": tentativas_list,
    }
    if partida.status in (Partida.STATUS_VITORIA, Partida.STATUS_DERROTA):
        payload["filme_revelado"] = FilmeResumoSerializer(partida.filme_alvo).data
    return payload


class FilmeListCreateAPIView(APIView):
    def get_permissions(self):
        return [IsAdminStaff()] if self.request.method == "POST" else [AllowAny()]

    @extend_schema(
        summary="Listar e buscar filmes",
        parameters=[
            OpenApiParameter("titulo", str, description="Busca parcial por título"),
            OpenApiParameter("genero", str, description="Filtro exato por gênero"),
            OpenApiParameter("ano", int, description="Ano de lançamento"),
            OpenApiParameter("diretor", str, description="Busca parcial por diretor"),
            OpenApiParameter("pagina", int, description="Número da página"),
            OpenApiParameter("limite", int, description="Itens por página (máx 100)"),
        ],
        responses={200: FilmeSerializer(many=True)},
    )
    def get(self, request):
        incluir_inativos = (
            request.query_params.get("incluir_inativos", "").lower() == "true"
            and _is_staff(request)
        )
        try:
            qs = filtrar_filmes(
                titulo=request.query_params.get("titulo") or "",
                genero=request.query_params.get("genero") or "",
                diretor=request.query_params.get("diretor") or "",
                ano_raw=request.query_params.get("ano") or "",
                incluir_inativos=incluir_inativos,
            )
        except JogoError as exc:
            return _handle_jogo_error(exc)

        paginator = ContratoPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        return paginator.get_paginated_response(FilmeSerializer(page, many=True).data)

    @extend_schema(
        summary="Cadastrar novo filme (Admin)",
        request=FilmeSerializer,
        responses={201: FilmeSerializer},
    )
    def post(self, request):
        serializer = FilmeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        filme = serializer.save()
        return Response(FilmeSerializer(filme).data, status=status.HTTP_201_CREATED)


class FilmeDetailAPIView(APIView):
    def get_permissions(self):
        return [IsAdminStaff()] if self.request.method in ("PUT", "DELETE") else [AllowAny()]

    @extend_schema(summary="Detalhar um filme", responses={200: FilmeSerializer})
    def get(self, request, pk: int):
        qs = Filme.objects.prefetch_related("generos")
        if not _is_staff(request):
            qs = qs.filter(ativo=True)
        filme = get_object_or_404(qs, pk=pk)
        return Response(FilmeSerializer(filme).data, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Atualizar um filme (Admin)",
        request=FilmeSerializer,
        responses={200: FilmeSerializer},
    )
    def put(self, request, pk: int):
        filme = get_object_or_404(Filme, pk=pk)
        serializer = FilmeSerializer(filme, data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = serializer.save()
        return Response(FilmeSerializer(updated).data, status=status.HTTP_200_OK)

    @extend_schema(summary="Desativar um filme (Admin)", responses={204: None})
    def delete(self, request, pk: int):
        filme = get_object_or_404(Filme, pk=pk)
        try:
            desativar_filme(filme)
        except JogoError as exc:
            return _handle_jogo_error(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


class GeneroListAPIView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        summary="Listar gêneros cadastrados",
        responses={200: GeneroSerializer(many=True)},
    )
    def get(self, request):
        generos = Genero.objects.all().order_by("nome")
        return Response(GeneroSerializer(generos, many=True).data, status=status.HTTP_200_OK)


class DesafioHojeAPIView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        summary="Consultar metadados do desafio do dia (sem revelar o filme)",
        responses={200: DesafioHojeSerializer},
    )
    def get(self, request):
        desafio = obter_desafio_hoje()
        if not desafio:
            return Response(
                {
                    "error": "Desafio diário indisponível no momento. Tente novamente mais tarde.",
                    "code": status.HTTP_404_NOT_FOUND,
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        data = {
            "data_desafio": desafio.data_desafio,
            "tentativas_maximas": 6,
            "partes_totais": 6,
        }
        return Response(DesafioHojeSerializer(data).data, status=status.HTTP_200_OK)


class PartidaCreateAPIView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        summary="Iniciar ou recuperar partida (Diária ou Aleatória)",
        request=PartidaCreateSerializer,
    )
    def post(self, request):
        serializer = PartidaCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        jogador_uuid = serializer.validated_data["jogador_uuid"]
        modo = serializer.validated_data.get("modo", Partida.MODO_DIARIO)

        try:
            partida, created = iniciar_ou_retomar_partida(jogador_uuid, modo)
        except JogoError as exc:
            return _handle_jogo_error(exc)

        code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
        return Response(_serialize_partida(partida), status=code)


class PartidaImagemAPIView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(summary="Obter fração liberada (X/6) do pôster da partida")
    def get(self, request, pk: int):
        partida = get_object_or_404(Partida.objects.select_related("filme_alvo"), pk=pk)
        jogador_uuid = (request.query_params.get("jogador_uuid") or "").strip()
        if jogador_uuid and str(partida.jogador_uuid) != jogador_uuid:
            return Response(
                {"error": "Recurso não encontrado", "code": status.HTTP_404_NOT_FOUND},
                status=status.HTTP_404_NOT_FOUND,
            )
        png_bytes = render_masked_poster(partida.filme_alvo, partida.partes_reveladas)
        response = HttpResponse(png_bytes, content_type="image/png")
        response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        return response


class PartidaTentativaCreateAPIView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        summary="Registrar palpite em uma partida",
        request=TentativaCreateSerializer,
    )
    def post(self, request, pk: int):
        serializer = TentativaCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            partida, tentativa = registrar_tentativa(
                partida_id=pk,
                filme_id=serializer.validated_data["filme_id"],
                jogador_uuid=serializer.validated_data.get("jogador_uuid"),
            )
        except JogoError as exc:
            return _handle_jogo_error(exc)

        filme_palpite = tentativa.filme_palpite
        payload = {
            "partida_id": partida.id,
            "numero_tentativa": tentativa.numero,
            "filme_palpite": {
                "id": filme_palpite.id,
                "titulo": filme_palpite.titulo,
                "ano_lancamento": filme_palpite.ano_lancamento,
            },
            "acertou": tentativa.acertou,
            "status_partida": partida.status,
            "partes_reveladas": partida.partes_reveladas,
            "tentativas_restantes": max(0, 6 - partida.tentativas_utilizadas),
            "imagem_revelacao_endpoint": f"/api/v1/partidas/{partida.id}/imagem",
        }
        if partida.status in (Partida.STATUS_VITORIA, Partida.STATUS_DERROTA):
            payload["filme_revelado"] = FilmeResumoSerializer(partida.filme_alvo).data

        return Response(payload, status=status.HTTP_201_CREATED)


class EstatisticasPublicasAPIView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        summary="Consultar estatísticas agregadas públicas",
        parameters=[
            OpenApiParameter("data_de", str, description="Data inicial YYYY-MM-DD"),
            OpenApiParameter("data_ate", str, description="Data final YYYY-MM-DD"),
        ],
    )
    def get(self, request):
        try:
            qs, data_de, data_ate = filtrar_partidas_finalizadas(
                data_de_raw=request.query_params.get("data_de"),
                data_ate_raw=request.query_params.get("data_ate"),
            )
        except JogoError as exc:
            return _handle_jogo_error(exc)

        resumo = calcular_resumo_partidas(qs)
        return Response(
            {
                "periodo": {
                    "data_de": data_de.isoformat() if data_de else None,
                    "data_ate": data_ate.isoformat() if data_ate else None,
                },
                **resumo,
            },
            status=status.HTTP_200_OK,
        )


class AdminRelatoriosAPIView(APIView):
    permission_classes = [IsAdminStaff]

    @extend_schema(
        summary="Relatório consolidado de desempenho (Admin)",
        parameters=[
            OpenApiParameter("data_de", str, description="Data inicial YYYY-MM-DD"),
            OpenApiParameter("data_ate", str, description="Data final YYYY-MM-DD"),
            OpenApiParameter("resultado", str, description="VITORIA ou DERROTA"),
            OpenApiParameter("filme_id", int, description="Filtrar por ID do filme"),
        ],
    )
    def get(self, request):
        try:
            relatorio = gerar_relatorio_admin(
                data_de_raw=request.query_params.get("data_de"),
                data_ate_raw=request.query_params.get("data_ate"),
                resultado_raw=request.query_params.get("resultado"),
                filme_id_raw=request.query_params.get("filme_id"),
            )
        except JogoError as exc:
            return _handle_jogo_error(exc)

        return Response(relatorio, status=status.HTTP_200_OK)


class DesafioListCreateAPIView(APIView):
    permission_classes = [IsAdminStaff]

    @extend_schema(summary="Listar desafios agendados (Admin)")
    def get(self, request):
        try:
            data_de = parse_date_param(request.query_params.get("data_de"), "data_de")
            data_ate = parse_date_param(request.query_params.get("data_ate"), "data_ate")
        except JogoError as exc:
            return _handle_jogo_error(exc)

        qs = DesafioDiario.objects.select_related("filme").all().order_by("-data_desafio")
        if data_de:
            qs = qs.filter(data_desafio__gte=data_de)
        if data_ate:
            qs = qs.filter(data_desafio__lte=data_ate)

        return Response(DesafioDiarioSerializer(qs, many=True).data, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Agendar desafio diário (Admin)",
        request=DesafioDiarioSerializer,
        responses={201: DesafioDiarioSerializer},
    )
    def post(self, request):
        serializer = DesafioDiarioSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        desafio = serializer.save(criado_por=request.user)
        return Response(DesafioDiarioSerializer(desafio).data, status=status.HTTP_201_CREATED)


class DesafioDetailAPIView(APIView):
    permission_classes = [IsAdminStaff]

    @extend_schema(summary="Detalhar desafio agendado (Admin)")
    def get(self, request, pk: int):
        desafio = get_object_or_404(DesafioDiario.objects.select_related("filme"), pk=pk)
        return Response(DesafioDiarioSerializer(desafio).data, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Atualizar desafio agendado (Admin)",
        request=DesafioDiarioSerializer,
        responses={200: DesafioDiarioSerializer},
    )
    def put(self, request, pk: int):
        desafio = get_object_or_404(DesafioDiario, pk=pk)
        serializer = DesafioDiarioSerializer(desafio, data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = serializer.save()
        return Response(DesafioDiarioSerializer(updated).data, status=status.HTTP_200_OK)

    @extend_schema(summary="Excluir desafio agendado (Admin)", responses={204: None})
    def delete(self, request, pk: int):
        desafio = get_object_or_404(DesafioDiario, pk=pk)
        try:
            excluir_desafio(desafio)
        except JogoError as exc:
            return _handle_jogo_error(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


class TMDBBuscaAPIView(APIView):
    permission_classes = [IsAdminStaff]

    @extend_schema(
        summary="Buscar candidatos de filmes na API externa TMDB (Admin)",
        parameters=[OpenApiParameter("query", str, required=True, description="Título para busca")],
    )
    def get(self, request):
        query = (request.query_params.get("query") or "").strip()
        if not query:
            raise ValidationError({"query": "Informe o título para buscar na TMDB."})
        try:
            resultados = search_movies(query)
        except TMDBError as exc:
            return Response(
                {"error": exc.message, "code": exc.status_code},
                status=exc.status_code,
            )
        return Response({"resultados": resultados}, status=status.HTTP_200_OK)


class TMDBDetalheAPIView(APIView):
    permission_classes = [IsAdminStaff]

    @extend_schema(summary="Carregar detalhes de um filme da TMDB para pré-preenchimento (Admin)")
    def get(self, request, tmdb_id: int):
        try:
            detalhes = get_movie_details(tmdb_id)
        except TMDBError as exc:
            return Response(
                {"error": exc.message, "code": exc.status_code},
                status=exc.status_code,
            )
        return Response(detalhes, status=status.HTTP_200_OK)


class AdminLoginAPIView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        summary="Autenticar administrador e emitir token Bearer",
        request=AdminLoginSerializer,
    )
    def post(self, request):
        serializer = AdminLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            user = autenticar_admin(
                request,
                serializer.validated_data["username"],
                serializer.validated_data["password"],
            )
        except JogoError as exc:
            return _handle_jogo_error(exc)

        token, _ = Token.objects.get_or_create(user=user)
        return Response(
            {"token": token.key, "usuario": _serialize_admin_user(user)},
            status=status.HTTP_200_OK,
        )


class AdminLogoutAPIView(APIView):
    permission_classes = [IsAdminStaff]

    @extend_schema(summary="Revogar token do administrador atual")
    def post(self, request):
        if request.auth and hasattr(request.auth, "delete"):
            request.auth.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AdminMeAPIView(APIView):
    permission_classes = [IsAdminStaff]

    @extend_schema(summary="Verificar sessão administrativa atual")
    def get(self, request):
        return Response(_serialize_admin_user(request.user), status=status.HTTP_200_OK)
