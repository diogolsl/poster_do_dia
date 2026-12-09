import random
from uuid import UUID

from django.contrib.auth import authenticate, get_user_model
from django.db import transaction
from django.utils import timezone

from core.models import DesafioDiario, Filme, Genero, Partida, Tentativa

User = get_user_model()


class JogoError(Exception):
    def __init__(self, message: str, status_code: int = 400, field: str | None = None):
        self.message = message
        self.status_code = status_code
        self.field = field
        super().__init__(message)


def autenticar_admin(request, identifier: str, password: str):
    """Autentica um administrador aceitando username ou e-mail."""
    ident = (identifier or "").strip()
    username = ident
    if "@" in ident:
        matched = User.objects.filter(email__iexact=ident).first()
        if matched:
            username = matched.username

    user = authenticate(request, username=username, password=password)
    if not user or not user.is_active:
        raise JogoError("Credenciais inválidas.", status_code=401)
    if not user.is_staff:
        raise JogoError("Usuário sem permissão de administrador.", status_code=403)
    return user


def sincronizar_generos(filme: Filme, nomes_generos: list[str] | None) -> None:
    if nomes_generos is None:
        return
    objetos = []
    for nome in nomes_generos:
        limpo = " ".join(nome.strip().split())
        if not limpo:
            continue
        genero = Genero.objects.filter(nome__iexact=limpo).first() or Genero.objects.create(
            nome=limpo
        )
        objetos.append(genero)
    filme.generos.set(objetos)


def filtrar_filmes(
    *,
    titulo: str = "",
    genero: str = "",
    diretor: str = "",
    ano_raw: str = "",
    incluir_inativos: bool = False,
):
    qs = Filme.objects.prefetch_related("generos").all()
    if not incluir_inativos:
        qs = qs.filter(ativo=True)

    titulo = (titulo or "").strip()
    if titulo:
        qs = qs.filter(titulo__icontains=titulo)

    genero = (genero or "").strip()
    if genero:
        qs = qs.filter(generos__nome__iexact=genero)

    diretor = (diretor or "").strip()
    if diretor:
        qs = qs.filter(diretor__icontains=diretor)

    ano_str = str(ano_raw or "").strip()
    if ano_str:
        if not ano_str.isdigit():
            raise JogoError("Informe um ano válido.", status_code=400, field="ano")
        ano = int(ano_str)
        if not (1888 <= ano <= 2100):
            raise JogoError(
                "Informe um ano válido entre 1888 e 2100.", status_code=400, field="ano"
            )
        qs = qs.filter(ano_lancamento=ano)

    return qs.distinct().order_by("id")


def desativar_filme(filme: Filme) -> None:
    hoje = timezone.localdate()
    if DesafioDiario.objects.filter(filme=filme, data_desafio__gte=hoje).exists():
        raise JogoError(
            "Este filme não pode ser excluído pois está agendado para um desafio diário.",
            status_code=409,
        )
    filme.ativo = False
    filme.save(update_fields=["ativo", "atualizado_em"])


def excluir_desafio(desafio: DesafioDiario) -> None:
    if desafio.partidas.exists():
        raise JogoError(
            "Não é possível remover este desafio pois já existem partidas registradas para ele.",
            status_code=409,
        )
    desafio.delete()


def obter_desafio_hoje() -> DesafioDiario | None:
    hoje = timezone.localdate()
    return (
        DesafioDiario.objects.select_related("filme")
        .filter(data_desafio=hoje, filme__ativo=True)
        .first()
    )


def iniciar_ou_retomar_partida(
    jogador_uuid: UUID, modo: str = Partida.MODO_DIARIO
) -> tuple[Partida, bool]:
    if modo == Partida.MODO_DIARIO:
        desafio = obter_desafio_hoje()
        if not desafio:
            raise JogoError(
                "Desafio diário indisponível no momento. Tente novamente mais tarde.",
                status_code=404,
            )
        partida, created = Partida.objects.get_or_create(
            desafio_diario=desafio,
            jogador_uuid=jogador_uuid,
            defaults={
                "filme_alvo": desafio.filme,
                "modo": Partida.MODO_DIARIO,
            },
        )
        return partida, created

    # Modo ALEATORIO
    filmes_ativos = list(Filme.objects.filter(ativo=True))
    if not filmes_ativos:
        raise JogoError(
            "Nenhum filme ativo disponível para partida aleatória.", status_code=404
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
    return partida, True


def registrar_tentativa(
    partida_id: int, filme_id: int, jogador_uuid: UUID | None = None
) -> tuple[Partida, Tentativa]:
    with transaction.atomic():
        partida = (
            Partida.objects.select_for_update()
            .select_related("filme_alvo", "desafio_diario")
            .filter(pk=partida_id)
            .first()
        )
        if not partida:
            raise JogoError("Recurso não encontrado", status_code=404)

        if jogador_uuid and partida.jogador_uuid != jogador_uuid:
            raise JogoError("Recurso não encontrado", status_code=404)

        if partida.status != Partida.STATUS_EM_ANDAMENTO or partida.tentativas_utilizadas >= 6:
            raise JogoError(
                "Esta partida já foi finalizada e não aceita novos palpites.",
                status_code=409,
            )

        filme_palpite = Filme.objects.filter(pk=filme_id, ativo=True).first()
        if not filme_palpite:
            raise JogoError("Recurso não encontrado", status_code=404)

        if Tentativa.objects.filter(partida=partida, filme_palpite=filme_palpite).exists():
            raise JogoError(
                "Este filme já foi utilizado como palpite nesta partida.",
                status_code=400,
                field="filme_id",
            )

        numero = partida.tentativas_utilizadas + 1
        acertou = filme_palpite.id == partida.filme_alvo_id

        tentativa = Tentativa.objects.create(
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

    return partida, tentativa


def calcular_estatisticas_jogador(jogador_uuid: UUID) -> dict:
    partidas = list(
        Partida.objects.filter(
            jogador_uuid=jogador_uuid,
            status__in=[Partida.STATUS_VITORIA, Partida.STATUS_DERROTA],
        )
        .order_by("finalizado_em", "id")
        .values_list("status", flat=True)
    )
    jogos = len(partidas)
    vitorias = sum(1 for st in partidas if st == Partida.STATUS_VITORIA)
    sequencia = 0
    for st in reversed(partidas):
        if st == Partida.STATUS_VITORIA:
            sequencia += 1
        else:
            break
    return {"jogos": jogos, "vitorias": vitorias, "sequencia": sequencia}
