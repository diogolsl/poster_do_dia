import os
import uuid
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from core.models import DesafioDiario, Filme, Genero, Partida, Tentativa
from core.services.poster import save_stylized_poster
from core.services.tmdb import TMDBError, get_movie_details

User = get_user_model()

SEED_FILMES = [
    {
        "slug": "interestelar",
        "tmdb_id": 157336,
        "titulo": "Interestelar",
        "ano_lancamento": 2014,
        "diretor": "Christopher Nolan",
        "sinopse": "Uma equipe de exploradores viaja através de um buraco de minhoca no espaço na tentativa de garantir a sobrevivência da humanidade.",
        "generos": ["Ficção científica", "Drama", "Aventura"],
    },
    {
        "slug": "matrix",
        "tmdb_id": 603,
        "titulo": "Matrix",
        "ano_lancamento": 1999,
        "diretor": "Lana Wachowski, Lilly Wachowski",
        "sinopse": "Um programador descobre que o mundo em que vive é uma simulação criada por máquinas inteligentes.",
        "generos": ["Ficção científica", "Ação"],
    },
    {
        "slug": "a_origem",
        "tmdb_id": 27205,
        "titulo": "A Origem",
        "ano_lancamento": 2010,
        "diretor": "Christopher Nolan",
        "sinopse": "Um ladrão que rouba segredos através da tecnologia de compartilhamento de sonhos recebe a missão inversa de plantar uma ideia.",
        "generos": ["Ficção científica", "Ação", "Suspense"],
    },
    {
        "slug": "blade_runner_2049",
        "tmdb_id": 335984,
        "titulo": "Blade Runner 2049",
        "ano_lancamento": 2017,
        "diretor": "Denis Villeneuve",
        "sinopse": "Um novo blade runner desenterra um segredo enterrado há muito tempo que pode mergulhar o que resta da sociedade no caos.",
        "generos": ["Ficção científica", "Drama"],
    },
    {
        "slug": "a_chegada",
        "tmdb_id": 329865,
        "titulo": "A Chegada",
        "ano_lancamento": 2016,
        "diretor": "Denis Villeneuve",
        "sinopse": "Uma linguista trabalha com os militares para se comunicar com formas de vida alienígenas após doze naves misteriosas pousarem na Terra.",
        "generos": ["Ficção científica", "Drama", "Mistério"],
    },
    {
        "slug": "grande_hotel_budapeste",
        "tmdb_id": 120467,
        "titulo": "O Grande Hotel Budapeste",
        "ano_lancamento": 2014,
        "diretor": "Wes Anderson",
        "sinopse": "As aventuras de Gustave H, um lendário concierge de um famoso hotel europeu, e seu fiel mensageiro Zero.",
        "generos": ["Comédia", "Drama"],
    },
    {
        "slug": "cidade_de_deus",
        "tmdb_id": 598,
        "titulo": "Cidade de Deus",
        "ano_lancamento": 2002,
        "diretor": "Fernando Meirelles, Kátia Lund",
        "sinopse": "Nas favelas do Rio de Janeiro, dois jovens seguem caminhos opostos: um se torna fotógrafo e o outro chefe do tráfico.",
        "generos": ["Drama", "Crime"],
    },
    {
        "slug": "parasita",
        "tmdb_id": 496243,
        "titulo": "Parasita",
        "ano_lancamento": 2019,
        "diretor": "Bong Joon-ho",
        "sinopse": "Toda a família de Ki-taek está desempregada e passa a se infiltrar na rotina de uma família rica.",
        "generos": ["Suspense", "Drama", "Comédia"],
    },
    {
        "slug": "clube_da_luta",
        "tmdb_id": 550,
        "titulo": "Clube da Luta",
        "ano_lancamento": 1999,
        "diretor": "David Fincher",
        "sinopse": "Um homem insone e um vendedor de sabão formam um clube de luta clandestino que evolui para algo muito maior.",
        "generos": ["Drama", "Suspense"],
    },
    {
        "slug": "poderoso_chefao",
        "tmdb_id": 238,
        "titulo": "O Poderoso Chefão",
        "ano_lancamento": 1972,
        "diretor": "Francis Ford Coppola",
        "sinopse": "O patriarca idoso de uma dinastia do crime organizado transfere o controle do seu império clandestino para seu filho relutante.",
        "generos": ["Drama", "Crime"],
    },
]


class Command(BaseCommand):
    help = "Popula o banco com administrador padrão, filmes de exemplo, desafios e partidas iniciais."

    def handle(self, *args, **options):
        admin_user = self._ensure_admin()
        filmes = self._ensure_filmes()
        desafios = self._ensure_desafios(filmes, admin_user)
        self._ensure_partidas(filmes, desafios)
        self.stdout.write(self.style.SUCCESS("Seed concluído com sucesso."))

    def _ensure_admin(self):
        username = os.environ.get("DJANGO_ADMIN_USER", "admin")
        email = os.environ.get("DJANGO_ADMIN_EMAIL", "admin@posterdodia.local")
        password = os.environ.get("DJANGO_ADMIN_PASSWORD", "admin123")

        user, created = User.objects.get_or_create(
            username=username,
            defaults={
                "email": email,
                "first_name": "Administrador",
                "is_staff": True,
                "is_superuser": True,
            },
        )
        if created:
            user.set_password(password)
            user.save()
        elif not user.is_staff:
            user.is_staff = True
            user.is_superuser = True
            user.save(update_fields=["is_staff", "is_superuser"])
        return user

    def _ensure_filmes(self) -> list[Filme]:
        posters_dir = Path(settings.MEDIA_ROOT) / "posters"
        posters_dir.mkdir(parents=True, exist_ok=True)
        has_tmdb_token = bool(getattr(settings, "TMDB_READ_ACCESS_TOKEN", "").strip())
        filmes = []

        for idx, item in enumerate(SEED_FILMES):
            poster_filename = f"filme_{item['slug']}.png"
            poster_path = posters_dir / poster_filename
            fallback_poster_url = f"/media/posters/{poster_filename}"
            if not poster_path.exists():
                save_stylized_poster(poster_path, idx)

            filme = Filme.objects.filter(tmdb_id=item["tmdb_id"]).first()
            precisa_poster_tmdb = has_tmdb_token and (
                filme is None or filme.poster_url.startswith("/media/posters/")
            )

            tmdb_poster_url = ""
            if precisa_poster_tmdb:
                try:
                    detalhes = get_movie_details(item["tmdb_id"])
                    tmdb_poster_url = (detalhes.get("poster_url") or "").strip()
                except TMDBError:
                    tmdb_poster_url = ""

            if filme is None:
                filme = Filme.objects.create(
                    tmdb_id=item["tmdb_id"],
                    titulo=item["titulo"],
                    ano_lancamento=item["ano_lancamento"],
                    diretor=item["diretor"],
                    sinopse=item["sinopse"],
                    poster_url=tmdb_poster_url or fallback_poster_url,
                    ativo=True,
                )
            elif tmdb_poster_url and filme.poster_url.startswith("/media/posters/"):
                filme.poster_url = tmdb_poster_url
                filme.save(update_fields=["poster_url", "atualizado_em"])

            generos_objs = []
            for nome_genero in item["generos"]:
                g, _ = Genero.objects.get_or_create(nome=nome_genero)
                generos_objs.append(g)
            filme.generos.set(generos_objs)
            filmes.append(filme)

        return filmes

    def _ensure_desafios(self, filmes: list[Filme], admin_user) -> list[DesafioDiario]:
        hoje = timezone.localdate()
        desafios = []
        # Agendar hoje (índice 0) e últimos 3 dias para dar histórico ao relatório
        offsets = [0, -1, -2, -3]
        for pos, offset in enumerate(offsets):
            data_alvo = hoje + timedelta(days=offset)
            filme = filmes[pos % len(filmes)]
            desafio, _ = DesafioDiario.objects.get_or_create(
                data_desafio=data_alvo,
                defaults={"filme": filme, "criado_por": admin_user},
            )
            desafios.append(desafio)
        return desafios

    def _ensure_partidas(self, filmes: list[Filme], desafios: list[DesafioDiario]):
        if Partida.objects.exists():
            return

        agora = timezone.now()
        # Cenários históricos para popular estatísticas e relatórios iniciais
        cenarios = [
            (desafios[1], Partida.STATUS_VITORIA, 2, -1),
            (desafios[1], Partida.STATUS_VITORIA, 4, -1),
            (desafios[1], Partida.STATUS_DERROTA, 6, -1),
            (desafios[1], Partida.STATUS_VITORIA, 3, -1),
            (desafios[2], Partida.STATUS_VITORIA, 1, -2),
            (desafios[2], Partida.STATUS_VITORIA, 5, -2),
            (desafios[2], Partida.STATUS_DERROTA, 6, -2),
            (desafios[2], Partida.STATUS_DERROTA, 6, -2),
            (desafios[3], Partida.STATUS_VITORIA, 3, -3),
            (desafios[3], Partida.STATUS_VITORIA, 4, -3),
            (desafios[3], Partida.STATUS_VITORIA, 2, -3),
            (desafios[3], Partida.STATUS_DERROTA, 6, -3),
        ]

        for desafio, status_p, total_tentativas, day_offset in cenarios:
            alvo = desafio.filme
            outros = [f for f in filmes if f.id != alvo.id]
            partida = Partida.objects.create(
                desafio_diario=desafio,
                filme_alvo=alvo,
                modo=Partida.MODO_DIARIO,
                jogador_uuid=uuid.uuid4(),
                status=status_p,
                tentativas_utilizadas=total_tentativas,
                finalizado_em=agora + timedelta(days=day_offset),
            )
            # Ajustar iniciado_em para a data do desafio passado
            Partida.objects.filter(pk=partida.pk).update(
                iniciado_em=agora + timedelta(days=day_offset)
            )
            for num in range(1, total_tentativas + 1):
                acertou = status_p == Partida.STATUS_VITORIA and num == total_tentativas
                palpite = alvo if acertou else outros[(num - 1) % len(outros)]
                Tentativa.objects.create(
                    partida=partida,
                    filme_palpite=palpite,
                    numero=num,
                    acertou=acertou,
                )
