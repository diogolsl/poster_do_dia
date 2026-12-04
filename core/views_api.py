import random
from datetime import date

from django.contrib.auth import authenticate, get_user_model
from django.db import transaction
from django.db.models import Avg, Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .exceptions import ConflictError
from .models import DesafioDiario, Filme, Genero, Partida, Tentativa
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
from .services.poster import render_masked_poster
from .services.tmdb import TMDBError, get_movie_details, search_movies

User = get_user_model()


def _parse_date_param(raw_value: str | None, field_name: str) -> date | None:
    if not raw_value:
        return None
    try:
        return date.fromisoformat(raw_value.strip())
    except ValueError as exc:
        raise ValidationError({field_name: "Informe uma data válida no formato YYYY-MM-DD."}) from exc


def _serialize_partida(partida: Partida) -> dict:
    tentativas_list = []
    for t in partida.tentativas.select_related("filme_palpite").order_by("numero"):
        tentativas_list.append(
            {
                "numero": t.numero,
                "filme_id": t.filme_palpite_id,
                "titulo": t.filme_palpite.titulo,
                "ano_lancamento": t.filme_palpite.ano_lancamento,
                "acertou": t.acertou,
            }
        )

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
        if self.request.method == "POST":
            return [IsAdminStaff()]
        return [AllowAny()]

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
        qs = Filme.objects.prefetch_related("generos").all()

        incluir_inativos = request.query_params.get("incluir_inativos", "").lower() == "true"
        is_staff = bool(request.user and request.user.is_authenticated and request.user.is_staff)
        if not (incluir_inativos and is_staff):
            qs = qs.filter(ativo=True)

        titulo = (request.query_params.get("titulo") or "").strip()
        if titulo:
            qs = qs.filter(titulo__icontains=titulo)

        genero = (request.query_params.get("genero") or "").strip()
        if genero:
            qs = qs.filter(generos__nome__iexact=genero)

        diretor = (request.query_params.get("diretor") or "").strip()
        if diretor:
            qs = qs.filter(diretor__icontains=diretor)

        ano_raw = (request.query_params.get("ano") or "").strip()
        if ano_raw:
            if not ano_raw.isdigit():
                raise ValidationError({"ano": "Informe um ano válido."})
            ano = int(ano_raw)
            if not (1888 <= ano <= 2100):
                raise ValidationError({"ano": "Informe um ano válido entre 1888 e 2100."})
            qs = qs.filter(ano_lancamento=ano)

        qs = qs.distinct().order_by("id")
        paginator = ContratoPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        serializer = FilmeSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)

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
        if self.request.method in ("PUT", "DELETE"):
            return [IsAdminStaff()]
        return [AllowAny()]

    @extend_schema(summary="Detalhar um filme", responses={200: FilmeSerializer})
    def get(self, request, pk: int):
        is_staff = bool(request.user and request.user.is_authenticated and request.user.is_staff)
        qs = Filme.objects.prefetch_related("generos")
        if not is_staff:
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
        hoje = timezone.localdate()
        if DesafioDiario.objects.filter(filme=filme, data_desafio__gte=hoje).exists():
            raise ConflictError(
                "Este filme não pode ser excluído pois está agendado para um desafio diário."
            )
        filme.ativo = False
        filme.save(update_fields=["ativo", "atualizado_em"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class GeneroListAPIView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(summary="Listar gêneros cadastrados", responses={200: GeneroSerializer(many=True)})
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
        hoje = timezone.localdate()
        desafio = DesafioDiario.objects.filter(data_desafio=hoje, filme__ativo=True).first()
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

        if modo == Partida.MODO_DIARIO:
            hoje = timezone.localdate()
            desafio = DesafioDiario.objects.select_related("filme").filter(
                data_desafio=hoje, filme__ativo=True
            ).first()
            if not desafio:
                return Response(
                    {
                        "error": "Desafio diário indisponível no momento. Tente novamente mais tarde.",
                        "code": status.HTTP_404_NOT_FOUND,
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )
            partida, created = Partida.objects.get_or_create(
                desafio_diario=desafio,
                jogador_uuid=jogador_uuid,
                defaults={
                    "filme_alvo": desafio.filme,
                    "modo": Partida.MODO_DIARIO,
                },
            )
            code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
            return Response(_serialize_partida(partida), status=code)

        # Modo ALEATORIO
        filmes_ativos = list(Filme.objects.filter(ativo=True))
        if not filmes_ativos:
            return Response(
                {
                    "error": "Nenhum filme ativo disponível para partida aleatória.",
                    "code": status.HTTP_404_NOT_FOUND,
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        ultima = (
            Partida.objects.filter(jogador_uuid=jogador_uuid, modo=Partida.MODO_ALEATORIO)
            .order_by("-iniciado_em")
            .first()
        )
        candidatos = (
            [f for f in filmes_ativos if not ultima or f.id != ultima.filme_alvo_id]
            if len(filmes_ativos) > 1
            else filmes_ativos
        )
        filme_escolhido = random.choice(candidatos)
        partida = Partida.objects.create(
            desafio_diario=None,
            filme_alvo=filme_escolhido,
            modo=Partida.MODO_ALEATORIO,
            jogador_uuid=jogador_uuid,
        )
        return Response(_serialize_partida(partida), status=status.HTTP_201_CREATED)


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
        filme_id = serializer.validated_data["filme_id"]
        jogador_uuid = serializer.validated_data.get("jogador_uuid")

        with transaction.atomic():
            partida = get_object_or_404(
                Partida.objects.select_for_update().select_related("filme_alvo"),
                pk=pk,
            )
            if jogador_uuid and partida.jogador_uuid != jogador_uuid:
                return Response(
                    {"error": "Recurso não encontrado", "code": status.HTTP_404_NOT_FOUND},
                    status=status.HTTP_404_NOT_FOUND,
                )

            if partida.status != Partida.STATUS_EM_ANDAMENTO or partida.tentativas_utilizadas >= 6:
                raise ConflictError("Esta partida já foi finalizada e não aceita novos palpites.")

            filme_palpite = get_object_or_404(Filme, pk=filme_id, ativo=True)

            if Tentativa.objects.filter(partida=partida, filme_palpite=filme_palpite).exists():
                raise ValidationError({"filme_id": "Este filme já foi utilizado como palpite nesta partida."})

            numero = partida.tentativas_utilizadas + 1
            acertou = filme_palpite.id == partida.filme_alvo_id

            Tentativa.objects.create(
                partida=partida,
                filme_palpite=filme_palpite,
                numero=numero,
                acertou=acertou,
            )

            partida.tentativas_utilizadas = numero
            if acertou:
                partida.status = Partida.STATUS_VITORIA
                partida.finalizado_em = timezone.now()
            elif numero >= 6:
                partida.status = Partida.STATUS_DERROTA
                partida.finalizado_em = timezone.now()

            partida.save(update_fields=["tentativas_utilizadas", "status", "finalizado_em"])

        payload = {
            "partida_id": partida.id,
            "numero_tentativa": numero,
            "filme_palpite": {
                "id": filme_palpite.id,
                "titulo": filme_palpite.titulo,
                "ano_lancamento": filme_palpite.ano_lancamento,
            },
            "acertou": acertou,
            "status_partida": partida.status,
            "partes_reveladas": partida.partes_reveladas,
            "tentativas_restantes": max(0, 6 - partida.tentativas_utilizadas),
            "imagem_revelacao_endpoint": f"/api/v1/partidas/{partida.id}/imagem",
        }
        if partida.status in (Partida.STATUS_VITORIA, Partida.STATUS_DERROTA):
            payload["filme_revelado"] = FilmeResumoSerializer(partida.filme_alvo).data

        return Response(payload, status=status.HTTP_201_CREATED)


def _filter_partidas_finalizadas(request):
    data_de = _parse_date_param(request.query_params.get("data_de"), "data_de")
    data_ate = _parse_date_param(request.query_params.get("data_ate"), "data_ate")
    if data_de and data_ate and data_de > data_ate:
        raise ValidationError({"data_de": "A data inicial não pode ser maior que a data final."})

    qs = Partida.objects.filter(
        status__in=[Partida.STATUS_VITORIA, Partida.STATUS_DERROTA]
    )
    if data_de:
        qs = qs.filter(iniciado_em__date__gte=data_de)
    if data_ate:
        qs = qs.filter(iniciado_em__date__lte=data_ate)
    return qs, data_de, data_ate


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
        qs, data_de, data_ate = _filter_partidas_finalizadas(request)
        total = qs.count()
        vitorias = qs.filter(status=Partida.STATUS_VITORIA).count()
        derrotas = qs.filter(status=Partida.STATUS_DERROTA).count()
        taxa = round((vitorias / total) * 100, 1) if total > 0 else 0.0
        media = (
            qs.filter(status=Partida.STATUS_VITORIA).aggregate(
                avg=Avg("tentativas_utilizadas")
            )["avg"]
            or 0.0
        )

        return Response(
            {
                "periodo": {
                    "data_de": data_de.isoformat() if data_de else None,
                    "data_ate": data_ate.isoformat() if data_ate else None,
                },
                "total_partidas_finalizadas": total,
                "vitorias": vitorias,
                "derrotas": derrotas,
                "taxa_vitoria_percentual": taxa,
                "media_tentativas": round(float(media), 2),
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
        qs, data_de, data_ate = _filter_partidas_finalizadas(request)

        resultado = (request.query_params.get("resultado") or "").strip().upper()
        if resultado:
            if resultado not in (Partida.STATUS_VITORIA, Partida.STATUS_DERROTA):
                raise ValidationError({"resultado": "Use VITORIA ou DERROTA."})
            qs = qs.filter(status=resultado)

        filme_id_raw = (request.query_params.get("filme_id") or "").strip()
        if filme_id_raw:
            if not filme_id_raw.isdigit():
                raise ValidationError({"filme_id": "Informe um ID de filme numérico."})
            qs = qs.filter(filme_alvo_id=int(filme_id_raw))

        total = qs.count()
        vitorias = qs.filter(status=Partida.STATUS_VITORIA).count()
        derrotas = qs.filter(status=Partida.STATUS_DERROTA).count()
        taxa = round((vitorias / total) * 100, 1) if total > 0 else 0.0
        media = (
            qs.filter(status=Partida.STATUS_VITORIA).aggregate(
                avg=Avg("tentativas_utilizadas")
            )["avg"]
            or 0.0
        )

        dist = {str(n): 0 for n in range(1, 7)}
        for row in (
            qs.filter(status=Partida.STATUS_VITORIA)
            .values("tentativas_utilizadas")
            .annotate(qtd=Count("id"))
        ):
            key = str(row["tentativas_utilizadas"])
            if key in dist:
                dist[key] = row["qtd"]

        dificeis_qs = (
            qs.values("filme_alvo_id", "filme_alvo__titulo", "filme_alvo__ano_lancamento")
            .annotate(
                total_partidas=Count("id"),
                vitorias=Count("id", filter=Q(status=Partida.STATUS_VITORIA)),
                derrotas=Count("id", filter=Q(status=Partida.STATUS_DERROTA)),
            )
        )
        filmes_mais_dificeis = []
        for item in dificeis_qs:
            tp = item["total_partidas"]
            taxa_derrota = round((item["derrotas"] / tp) * 100, 1) if tp > 0 else 0.0
            filmes_mais_dificeis.append(
                {
                    "filme_id": item["filme_alvo_id"],
                    "titulo": item["filme_alvo__titulo"],
                    "ano_lancamento": item["filme_alvo__ano_lancamento"],
                    "partidas": tp,
                    "vitorias": item["vitorias"],
                    "derrotas": item["derrotas"],
                    "taxa_derrota_percentual": taxa_derrota,
                }
            )
        filmes_mais_dificeis.sort(
            key=lambda x: (-x["taxa_derrota_percentual"], -x["partidas"], x["titulo"])
        )

        return Response(
            {
                "periodo": {
                    "data_de": data_de.isoformat() if data_de else None,
                    "data_ate": data_ate.isoformat() if data_ate else None,
                },
                "total_partidas_finalizadas": total,
                "vitorias": vitorias,
                "derrotas": derrotas,
                "taxa_vitoria_percentual": taxa,
                "media_tentativas": round(float(media), 2),
                "distribuicao_tentativas": dist,
                "filmes_mais_dificeis": filmes_mais_dificeis,
            },
            status=status.HTTP_200_OK,
        )


class DesafioListCreateAPIView(APIView):
    permission_classes = [IsAdminStaff]

    @extend_schema(summary="Listar desafios agendados (Admin)")
    def get(self, request):
        data_de = _parse_date_param(request.query_params.get("data_de"), "data_de")
        data_ate = _parse_date_param(request.query_params.get("data_ate"), "data_ate")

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
        if desafio.partidas.exists():
            raise ConflictError(
                "Não é possível remover este desafio pois já existem partidas registradas para ele."
            )
        desafio.delete()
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

    @extend_schema(summary="Autenticar administrador e emitir token Bearer", request=AdminLoginSerializer)
    def post(self, request):
        serializer = AdminLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        identifier = serializer.validated_data["username"].strip()
        password = serializer.validated_data["password"]

        username = identifier
        if "@" in identifier:
            matched_user = User.objects.filter(email__iexact=identifier).first()
            if matched_user:
                username = matched_user.username

        user = authenticate(request, username=username, password=password)
        if not user or not user.is_active:
            return Response(
                {"error": "Credenciais inválidas.", "code": status.HTTP_401_UNAUTHORIZED},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        if not user.is_staff:
            return Response(
                {"error": "Usuário sem permissão de administrador.", "code": status.HTTP_403_FORBIDDEN},
                status=status.HTTP_403_FORBIDDEN,
            )

        token, _ = Token.objects.get_or_create(user=user)
        return Response(
            {
                "token": token.key,
                "usuario": {
                    "id": user.id,
                    "username": user.username,
                    "nome": user.get_full_name() or user.username,
                    "email": user.email,
                },
            },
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
        user = request.user
        return Response(
            {
                "id": user.id,
                "username": user.username,
                "nome": user.get_full_name() or user.username,
                "email": user.email,
            },
            status=status.HTTP_200_OK,
        )
