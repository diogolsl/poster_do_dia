import uuid
from datetime import timedelta
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from core.models import DesafioDiario, Filme, Genero, Partida

User = get_user_model()


class PosterDoDiaAPITests(APITestCase):
    def setUp(self):
        cache.clear()
        self.admin_user = User.objects.create_user(
            username="admin_test",
            email="admin@test.local",
            password="secret123",
            is_staff=True,
        )
        self.normal_user = User.objects.create_user(
            username="player_test",
            email="player@test.local",
            password="secret123",
            is_staff=False,
        )

        self.g_ficcao = Genero.objects.create(nome="Ficção científica")
        self.g_drama = Genero.objects.create(nome="Drama")

        self.filme_alvo = Filme.objects.create(
            tmdb_id=157336,
            titulo="Interestelar",
            ano_lancamento=2014,
            diretor="Christopher Nolan",
            sinopse="Viagem espacial.",
            poster_url="/media/posters/teste_1.png",
            ativo=True,
        )
        self.filme_alvo.generos.set([self.g_ficcao, self.g_drama])

        self.filme_outro = Filme.objects.create(
            tmdb_id=603,
            titulo="Matrix",
            ano_lancamento=1999,
            diretor="Lana Wachowski",
            sinopse="Realidade simulada.",
            poster_url="/media/posters/teste_2.png",
            ativo=True,
        )
        self.filme_outro.generos.set([self.g_ficcao])

        self.hoje = timezone.localdate()
        self.desafio_hoje = DesafioDiario.objects.create(
            filme=self.filme_alvo,
            data_desafio=self.hoje,
            criado_por=self.admin_user,
        )

    def _login_admin(self):
        resp = self.client.post(
            "/api/v1/admin/login",
            {"username": "admin_test", "password": "secret123"},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        token = resp.data["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return token

    def test_listar_e_filtrar_filmes_publico(self):
        resp = self.client.get("/api/v1/filmes?titulo=inter&ano=2014&genero=Drama")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["total"], 1)
        self.assertEqual(resp.data["resultados"][0]["titulo"], "Interestelar")

        resp_invalid = self.client.get("/api/v1/filmes?ano=abc")
        self.assertEqual(resp_invalid.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(resp_invalid.data["code"], 400)

        resp_detail = self.client.get(f"/api/v1/filmes/{self.filme_alvo.id}")
        self.assertEqual(resp_detail.status_code, status.HTTP_200_OK)

        resp_404 = self.client.get("/api/v1/filmes/999999")
        self.assertEqual(resp_404.status_code, status.HTTP_404_NOT_FOUND)

    def test_auth_admin_e_permissoes(self):
        # Sem autenticação -> 401
        resp = self.client.post(
            "/api/v1/filmes",
            {"titulo": "Sem Auth", "poster_url": "https://exemplo.com/a.jpg"},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

        # Usuário comum -> 403 no login admin
        resp_login_comum = self.client.post(
            "/api/v1/admin/login",
            {"username": "player_test", "password": "secret123"},
            format="json",
        )
        self.assertEqual(resp_login_comum.status_code, status.HTTP_403_FORBIDDEN)

        # Admin com token Bearer -> 201
        self._login_admin()
        resp_ok = self.client.post(
            "/api/v1/filmes",
            {
                "titulo": "A Origem",
                "ano_lancamento": 2010,
                "diretor": "Christopher Nolan",
                "sinopse": "Sonhos.",
                "poster_url": "https://exemplo.com/origem.jpg",
                "generos": ["Ficção científica", "Suspense"],
                "tmdb_id": 27205,
            },
            format="json",
        )
        self.assertEqual(resp_ok.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp_ok.data["titulo"], "A Origem")

        # tmdb_id duplicado -> 409
        resp_dup = self.client.post(
            "/api/v1/filmes",
            {
                "titulo": "A Origem 2",
                "poster_url": "https://exemplo.com/origem2.jpg",
                "tmdb_id": 27205,
            },
            format="json",
        )
        self.assertEqual(resp_dup.status_code, status.HTTP_409_CONFLICT)

    def test_desativar_filme_agendado_bloqueado_e_nao_agendado_ok(self):
        self._login_admin()
        # Filme agendado para hoje -> 409
        resp_block = self.client.delete(f"/api/v1/filmes/{self.filme_alvo.id}")
        self.assertEqual(resp_block.status_code, status.HTTP_409_CONFLICT)

        # Filme não agendado -> 204 e ativo=False
        resp_del = self.client.delete(f"/api/v1/filmes/{self.filme_outro.id}")
        self.assertEqual(resp_del.status_code, status.HTTP_204_NO_CONTENT)
        self.filme_outro.refresh_from_db()
        self.assertFalse(self.filme_outro.ativo)

    def test_desafio_hoje_nao_vaza_gabarito(self):
        resp = self.client.get("/api/v1/desafio-hoje")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn("data_desafio", resp.data)
        self.assertNotIn("titulo", resp.data)
        self.assertNotIn("filme_id", resp.data)
        self.assertNotIn("poster_url", resp.data)

    def test_fluxo_completo_partida_diaria_vitoria_e_imagem(self):
        jogador = str(uuid.uuid4())

        # Inicia partida diária -> 201
        r1 = self.client.post(
            "/api/v1/partidas",
            {"jogador_uuid": jogador, "modo": "DIARIO"},
            format="json",
        )
        self.assertEqual(r1.status_code, status.HTTP_201_CREATED)
        partida_id = r1.data["partida_id"]
        self.assertEqual(r1.data["partes_reveladas"], 1)
        self.assertNotIn("filme_revelado", r1.data)

        # Recupera mesma partida diária -> 200
        r1_again = self.client.post(
            "/api/v1/partidas",
            {"jogador_uuid": jogador, "modo": "DIARIO"},
            format="json",
        )
        self.assertEqual(r1_again.status_code, status.HTTP_200_OK)
        self.assertEqual(r1_again.data["partida_id"], partida_id)

        # Imagem 1/6
        img_1 = self.client.get(f"/api/v1/partidas/{partida_id}/imagem")
        self.assertEqual(img_1.status_code, status.HTTP_200_OK)
        self.assertEqual(img_1["Content-Type"], "image/png")

        # Palpite errado -> avança para 2/6
        t1 = self.client.post(
            f"/api/v1/partidas/{partida_id}/tentativas",
            {"filme_id": self.filme_outro.id},
            format="json",
        )
        self.assertEqual(t1.status_code, status.HTTP_201_CREATED)
        self.assertFalse(t1.data["acertou"])
        self.assertEqual(t1.data["status_partida"], "EM_ANDAMENTO")
        self.assertEqual(t1.data["partes_reveladas"], 2)
        self.assertNotIn("filme_revelado", t1.data)

        # Palpite certo -> VITORIA e 6/6
        t2 = self.client.post(
            f"/api/v1/partidas/{partida_id}/tentativas",
            {"filme_id": self.filme_alvo.id},
            format="json",
        )
        self.assertEqual(t2.status_code, status.HTTP_201_CREATED)
        self.assertTrue(t2.data["acertou"])
        self.assertEqual(t2.data["status_partida"], "VITORIA")
        self.assertEqual(t2.data["partes_reveladas"], 6)
        self.assertEqual(t2.data["filme_revelado"]["titulo"], "Interestelar")

        img_6 = self.client.get(f"/api/v1/partidas/{partida_id}/imagem")
        self.assertEqual(img_6.status_code, status.HTTP_200_OK)
        self.assertNotEqual(img_1.content, img_6.content)

        # Palpite após partida finalizada -> 409
        t_extra = self.client.post(
            f"/api/v1/partidas/{partida_id}/tentativas",
            {"filme_id": self.filme_outro.id},
            format="json",
        )
        self.assertEqual(t_extra.status_code, status.HTTP_409_CONFLICT)

    def test_partida_aleatoria_e_derrota_em_6_tentativas(self):
        # Cria mais filmes para ter 6 palpites errados distintos
        extras = []
        for i in range(6):
            extras.append(
                Filme.objects.create(
                    titulo=f"Filme Extra {i}",
                    ano_lancamento=2000 + i,
                    poster_url=f"/media/posters/extra_{i}.png",
                    ativo=True,
                )
            )
        # Deixa apenas 1 filme fora para garantir alvo conhecido ou usar alvo dinâmico
        jogador = str(uuid.uuid4())
        r = self.client.post(
            "/api/v1/partidas",
            {"jogador_uuid": jogador, "modo": "ALEATORIO"},
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        partida = Partida.objects.get(pk=r.data["partida_id"])
        errados = list(Filme.objects.filter(ativo=True).exclude(pk=partida.filme_alvo_id)[:6])

        last_resp = None
        for f in errados:
            last_resp = self.client.post(
                f"/api/v1/partidas/{partida.id}/tentativas",
                {"filme_id": f.id},
                format="json",
            )
            self.assertEqual(last_resp.status_code, status.HTTP_201_CREATED)

        self.assertEqual(last_resp.data["status_partida"], "DERROTA")
        self.assertEqual(last_resp.data["partes_reveladas"], 6)
        self.assertIn("filme_revelado", last_resp.data)

    def test_estatisticas_e_relatorios_admin(self):
        Partida.objects.create(
            desafio_diario=self.desafio_hoje,
            filme_alvo=self.filme_alvo,
            modo=Partida.MODO_DIARIO,
            jogador_uuid=uuid.uuid4(),
            status=Partida.STATUS_VITORIA,
            tentativas_utilizadas=3,
            finalizado_em=timezone.now(),
        )
        Partida.objects.create(
            filme_alvo=self.filme_outro,
            modo=Partida.MODO_ALEATORIO,
            jogador_uuid=uuid.uuid4(),
            status=Partida.STATUS_DERROTA,
            tentativas_utilizadas=6,
            finalizado_em=timezone.now(),
        )

        r_pub = self.client.get("/api/v1/estatisticas")
        self.assertEqual(r_pub.status_code, status.HTTP_200_OK)
        self.assertEqual(r_pub.data["total_partidas_finalizadas"], 2)
        self.assertEqual(r_pub.data["vitorias"], 1)
        self.assertEqual(r_pub.data["derrotas"], 1)

        # Relatório exige admin
        r_unauth = self.client.get("/api/v1/admin/relatorios")
        self.assertEqual(r_unauth.status_code, status.HTTP_401_UNAUTHORIZED)

        self._login_admin()
        r_admin = self.client.get("/api/v1/admin/relatorios")
        self.assertEqual(r_admin.status_code, status.HTTP_200_OK)
        self.assertEqual(r_admin.data["distribuicao_tentativas"]["3"], 1)
        self.assertGreaterEqual(len(r_admin.data["filmes_mais_dificeis"]), 2)

    def test_desafios_crud_admin(self):
        self._login_admin()
        amanha = (self.hoje + timedelta(days=1)).isoformat()

        r_post = self.client.post(
            "/api/v1/desafios",
            {"filme_id": self.filme_outro.id, "data_desafio": amanha},
            format="json",
        )
        self.assertEqual(r_post.status_code, status.HTTP_201_CREATED)
        desafio_id = r_post.data["id"]

        # Data duplicada -> 409
        r_dup = self.client.post(
            "/api/v1/desafios",
            {"filme_id": self.filme_alvo.id, "data_desafio": amanha},
            format="json",
        )
        self.assertEqual(r_dup.status_code, status.HTTP_409_CONFLICT)

        r_del = self.client.delete(f"/api/v1/desafios/{desafio_id}")
        self.assertEqual(r_del.status_code, status.HTTP_204_NO_CONTENT)

    @override_settings(TMDB_READ_ACCESS_TOKEN="")
    def test_tmdb_sem_token_retorna_503(self):
        self._login_admin()
        r = self.client.get("/api/v1/admin/tmdb/busca?query=Matrix")
        self.assertEqual(r.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)

    @override_settings(TMDB_READ_ACCESS_TOKEN="fake-token")
    @patch("core.services.tmdb.requests.get")
    def test_tmdb_busca_e_detalhes_mockados(self, mock_get):
        self._login_admin()

        resp_config = MagicMock(status_code=200)
        resp_config.json.return_value = {
            "images": {
                "secure_base_url": "https://image.tmdb.org/t/p/",
                "poster_sizes": ["w500"],
            }
        }

        resp_search = MagicMock(status_code=200)
        resp_search.json.return_value = {
            "results": [
                {
                    "id": 603,
                    "title": "Matrix",
                    "original_title": "The Matrix",
                    "release_date": "1999-03-30",
                    "overview": "Um hacker descobre a verdade.",
                    "poster_path": "/matrix.jpg",
                }
            ]
        }

        resp_details = MagicMock(status_code=200)
        resp_details.json.return_value = {
            "id": 603,
            "title": "Matrix",
            "original_title": "The Matrix",
            "release_date": "1999-03-30",
            "overview": "Um hacker descobre a verdade.",
            "poster_path": "/matrix.jpg",
            "genres": [{"id": 28, "name": "Ação"}],
            "credits": {"crew": [{"job": "Director", "name": "Lana Wachowski"}]},
        }

        mock_get.side_effect = [resp_search, resp_config, resp_details]

        r_busca = self.client.get("/api/v1/admin/tmdb/busca?query=Matrix")
        self.assertEqual(r_busca.status_code, status.HTTP_200_OK)
        self.assertEqual(len(r_busca.data["resultados"]), 1)
        self.assertEqual(r_busca.data["resultados"][0]["tmdb_id"], 603)

        r_det = self.client.get("/api/v1/admin/tmdb/filmes/603")
        self.assertEqual(r_det.status_code, status.HTTP_200_OK)
        self.assertEqual(r_det.data["diretor"], "Lana Wachowski")
        self.assertEqual(r_det.data["generos"], ["Ação"])

    def test_paginas_web_e_swagger_carregam(self):
        for url in [
            "/",
            "/admin-painel/login/",
            "/admin-painel/catalogo/",
            "/admin-painel/desafios/",
            "/admin-painel/relatorios/",
            "/api-docs/",
        ]:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, status.HTTP_200_OK, f"Falha em {url}")
