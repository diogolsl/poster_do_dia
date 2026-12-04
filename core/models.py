from django.conf import settings
from django.db import models
from django.db.models import Q


class Genero(models.Model):
    nome = models.CharField(max_length=80, unique=True)

    class Meta:
        db_table = "generos"
        ordering = ["nome"]
        verbose_name = "Gênero"
        verbose_name_plural = "Gêneros"

    def __str__(self):
        return self.nome


class Filme(models.Model):
    tmdb_id = models.IntegerField(unique=True, null=True, blank=True)
    titulo = models.CharField(max_length=200, db_index=True)
    ano_lancamento = models.SmallIntegerField(null=True, blank=True, db_index=True)
    diretor = models.CharField(max_length=160, blank=True, default="")
    sinopse = models.TextField(blank=True, default="")
    poster_url = models.TextField()
    ativo = models.BooleanField(default=True)
    generos = models.ManyToManyField(Genero, related_name="filmes", blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "filmes"
        ordering = ["-id"]
        verbose_name = "Filme"
        verbose_name_plural = "Filmes"
        constraints = [
            models.CheckConstraint(
                condition=Q(ano_lancamento__isnull=True)
                | Q(ano_lancamento__gte=1888, ano_lancamento__lte=2100),
                name="ck_filmes_ano",
            )
        ]

    def __str__(self):
        ano = f" ({self.ano_lancamento})" if self.ano_lancamento else ""
        return f"{self.titulo}{ano}"


class DesafioDiario(models.Model):
    filme = models.ForeignKey(
        Filme, on_delete=models.RESTRICT, related_name="desafios"
    )
    data_desafio = models.DateField(unique=True)
    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="desafios_criados",
    )
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "desafios_diarios"
        ordering = ["-data_desafio"]
        verbose_name = "Desafio Diário"
        verbose_name_plural = "Desafios Diários"

    def __str__(self):
        return f"{self.data_desafio} - {self.filme.titulo}"


class Partida(models.Model):
    MODO_DIARIO = "DIARIO"
    MODO_ALEATORIO = "ALEATORIO"
    MODO_CHOICES = [
        (MODO_DIARIO, "Diário"),
        (MODO_ALEATORIO, "Aleatório"),
    ]

    STATUS_EM_ANDAMENTO = "EM_ANDAMENTO"
    STATUS_VITORIA = "VITORIA"
    STATUS_DERROTA = "DERROTA"
    STATUS_CHOICES = [
        (STATUS_EM_ANDAMENTO, "Em andamento"),
        (STATUS_VITORIA, "Vitória"),
        (STATUS_DERROTA, "Derrota"),
    ]

    desafio_diario = models.ForeignKey(
        DesafioDiario,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        related_name="partidas",
    )
    filme_alvo = models.ForeignKey(
        Filme, on_delete=models.RESTRICT, related_name="partidas_como_alvo"
    )
    modo = models.CharField(
        max_length=20, choices=MODO_CHOICES, default=MODO_DIARIO
    )
    jogador_uuid = models.UUIDField(db_index=True)
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_EM_ANDAMENTO
    )
    tentativas_utilizadas = models.SmallIntegerField(default=0)
    iniciado_em = models.DateTimeField(auto_now_add=True)
    finalizado_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "partidas"
        ordering = ["-iniciado_em"]
        verbose_name = "Partida"
        verbose_name_plural = "Partidas"
        constraints = [
            models.UniqueConstraint(
                fields=["desafio_diario", "jogador_uuid"],
                condition=Q(desafio_diario__isnull=False),
                name="uq_partida_por_jogador_desafio",
            ),
            models.CheckConstraint(
                condition=Q(tentativas_utilizadas__gte=0, tentativas_utilizadas__lte=6),
                name="ck_partidas_tentativas",
            ),
        ]

    @property
    def partes_reveladas(self) -> int:
        if self.status in (self.STATUS_VITORIA, self.STATUS_DERROTA):
            return 6
        return min(self.tentativas_utilizadas + 1, 6)

    def __str__(self):
        return f"Partida #{self.id} ({self.modo} - {self.status})"


class Tentativa(models.Model):
    partida = models.ForeignKey(
        Partida, on_delete=models.CASCADE, related_name="tentativas"
    )
    filme_palpite = models.ForeignKey(
        Filme, on_delete=models.RESTRICT, related_name="tentativas_como_palpite"
    )
    numero = models.SmallIntegerField()
    acertou = models.BooleanField()
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "tentativas"
        ordering = ["numero"]
        verbose_name = "Tentativa"
        verbose_name_plural = "Tentativas"
        constraints = [
            models.UniqueConstraint(
                fields=["partida", "numero"], name="uq_tentativa_por_numero"
            ),
            models.CheckConstraint(
                condition=Q(numero__gte=1, numero__lte=6),
                name="ck_tentativas_numero",
            ),
        ]

    def __str__(self):
        return f"Tentativa {self.numero} - Partida #{self.partida_id}"
