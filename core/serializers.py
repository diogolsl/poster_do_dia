from rest_framework import serializers

from .exceptions import ConflictError
from .models import DesafioDiario, Filme, Genero


class GeneroSerializer(serializers.ModelSerializer):
    class Meta:
        model = Genero
        fields = ["id", "nome"]


class GenerosField(serializers.ListField):
    def to_representation(self, data):
        if hasattr(data, "values_list"):
            return sorted(data.values_list("nome", flat=True))
        return super().to_representation(data)


class FilmeSerializer(serializers.ModelSerializer):
    generos = GenerosField(
        child=serializers.CharField(max_length=80),
        required=False,
        allow_empty=True,
    )

    class Meta:
        model = Filme
        fields = [
            "id",
            "tmdb_id",
            "titulo",
            "ano_lancamento",
            "diretor",
            "sinopse",
            "poster_url",
            "generos",
            "ativo",
            "criado_em",
            "atualizado_em",
        ]
        read_only_fields = ["id", "criado_em", "atualizado_em"]
        extra_kwargs = {
            "tmdb_id": {"validators": []},  # Tratado para retornar 409 Conflict
        }

    def validate_titulo(self, value):
        cleaned = (value or "").strip()
        if not cleaned:
            raise serializers.ValidationError("O título do filme é obrigatório.")
        return cleaned

    def validate_ano_lancamento(self, value):
        if value is not None and not (1888 <= value <= 2100):
            raise serializers.ValidationError("Informe um ano válido entre 1888 e 2100.")
        return value

    def validate_poster_url(self, value):
        cleaned = (value or "").strip()
        if not cleaned:
            raise serializers.ValidationError("A URL ou caminho do pôster é obrigatório.")
        if not cleaned.startswith(("http://", "https://", "/media/", "/static/")):
            raise serializers.ValidationError(
                "A URL do pôster deve começar com http://, https://, /media/ ou /static/."
            )
        return cleaned

    def validate_tmdb_id(self, value):
        if value is None:
            return None
        qs = Filme.objects.filter(tmdb_id=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ConflictError("Já existe um filme cadastrado com este tmdb_id.")
        return value

    def _sync_generos(self, filme: Filme, nomes_generos: list[str] | None):
        if nomes_generos is None:
            return
        objetos = []
        for nome in nomes_generos:
            limpo = " ".join(nome.strip().split())
            if not limpo:
                continue
            existente = Genero.objects.filter(nome__iexact=limpo).first()
            if existente:
                objetos.append(existente)
            else:
                objetos.append(Genero.objects.create(nome=limpo))
        filme.generos.set(objetos)

    def create(self, validated_data):
        generos_data = validated_data.pop("generos", [])
        filme = Filme.objects.create(**validated_data)
        self._sync_generos(filme, generos_data)
        return filme

    def update(self, instance, validated_data):
        generos_data = validated_data.pop("generos", None)
        for attr, val in validated_data.items():
            setattr(instance, attr, val)
        instance.save()
        if generos_data is not None:
            self._sync_generos(instance, generos_data)
        return instance


class FilmeResumoSerializer(serializers.ModelSerializer):
    generos = serializers.SerializerMethodField()

    class Meta:
        model = Filme
        fields = ["id", "titulo", "ano_lancamento", "diretor", "generos", "sinopse"]

    def get_generos(self, obj):
        return sorted(obj.generos.values_list("nome", flat=True))


class DesafioDiarioSerializer(serializers.ModelSerializer):
    filme_id = serializers.PrimaryKeyRelatedField(
        queryset=Filme.objects.all(), source="filme"
    )
    filme_titulo = serializers.CharField(source="filme.titulo", read_only=True)

    class Meta:
        model = DesafioDiario
        fields = [
            "id",
            "filme_id",
            "filme_titulo",
            "data_desafio",
            "criado_em",
            "atualizado_em",
        ]
        read_only_fields = ["id", "filme_titulo", "criado_em", "atualizado_em"]
        extra_kwargs = {
            "data_desafio": {"validators": []},  # Tratado para retornar 409 Conflict
        }

    def validate_data_desafio(self, value):
        qs = DesafioDiario.objects.filter(data_desafio=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ConflictError("Já existe um desafio agendado para esta data.")
        return value


class DesafioHojeSerializer(serializers.Serializer):
    data_desafio = serializers.DateField()
    tentativas_maximas = serializers.IntegerField()
    partes_totais = serializers.IntegerField()


class PartidaCreateSerializer(serializers.Serializer):
    jogador_uuid = serializers.UUIDField()
    modo = serializers.ChoiceField(
        choices=["DIARIO", "ALEATORIO"], default="DIARIO", required=False
    )


class TentativaCreateSerializer(serializers.Serializer):
    filme_id = serializers.IntegerField(min_value=1)
    jogador_uuid = serializers.UUIDField(required=False)


class AdminLoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(max_length=256, write_only=True)
