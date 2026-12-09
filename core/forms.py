from django import forms
from django.db.models import Q

from .models import DesafioDiario, Filme
from .services.jogo import sincronizar_generos


class AdminLoginForm(forms.Form):
    username = forms.CharField(
        label="Usuário ou e-mail",
        max_length=150,
        widget=forms.TextInput(attrs={"placeholder": "admin", "autocomplete": "username"}),
    )
    password = forms.CharField(
        label="Senha",
        max_length=256,
        widget=forms.PasswordInput(
            attrs={"placeholder": "••••••••", "autocomplete": "current-password"}
        ),
    )


class FilmeForm(forms.ModelForm):
    generos_texto = forms.CharField(
        label="Gêneros (separados por vírgula)",
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "Ex: Ficção científica, Drama"}),
    )

    class Meta:
        model = Filme
        fields = [
            "tmdb_id",
            "titulo",
            "ano_lancamento",
            "diretor",
            "poster_url",
            "sinopse",
            "ativo",
        ]
        widgets = {
            "tmdb_id": forms.HiddenInput(),
            "ano_lancamento": forms.NumberInput(attrs={"min": 1888, "max": 2100}),
            "poster_url": forms.TextInput(
                attrs={"placeholder": "https://... ou /media/posters/..."}
            ),
            "sinopse": forms.Textarea(attrs={"rows": 3}),
            "ativo": forms.CheckboxInput(attrs={"style": "width: auto;"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and "generos_texto" not in self.initial:
            nomes = sorted(self.instance.generos.values_list("nome", flat=True))
            self.initial["generos_texto"] = ", ".join(nomes)

    def clean_titulo(self):
        cleaned = (self.cleaned_data.get("titulo") or "").strip()
        if not cleaned:
            raise forms.ValidationError("O título do filme é obrigatório.")
        return cleaned

    def clean_ano_lancamento(self):
        ano = self.cleaned_data.get("ano_lancamento")
        if ano is not None and not (1888 <= ano <= 2100):
            raise forms.ValidationError("Informe um ano válido entre 1888 e 2100.")
        return ano

    def clean_poster_url(self):
        cleaned = (self.cleaned_data.get("poster_url") or "").strip()
        if not cleaned:
            raise forms.ValidationError("A URL ou caminho do pôster é obrigatório.")
        if not cleaned.startswith(("http://", "https://", "/media/", "/static/")):
            raise forms.ValidationError(
                "A URL do pôster deve começar com http://, https://, /media/ ou /static/."
            )
        return cleaned

    def clean_tmdb_id(self):
        tmdb_id = self.cleaned_data.get("tmdb_id")
        if tmdb_id is None:
            return None
        qs = Filme.objects.filter(tmdb_id=tmdb_id)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError("Já existe um filme cadastrado com este tmdb_id.")
        return tmdb_id

    def save(self, commit=True):
        filme = super().save(commit=commit)
        if commit:
            raw_generos = self.cleaned_data.get("generos_texto") or ""
            lista = [g.strip() for g in raw_generos.split(",") if g.strip()]
            sincronizar_generos(filme, lista)
        return filme


class DesafioDiarioForm(forms.ModelForm):
    class Meta:
        model = DesafioDiario
        fields = ["data_desafio", "filme"]
        widgets = {
            "data_desafio": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
        }
        error_messages = {
            "data_desafio": {
                "unique": "Já existe um desafio agendado para esta data.",
            }
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        qs = Filme.objects.filter(ativo=True)
        if self.instance and self.instance.pk and self.instance.filme_id:
            qs = Filme.objects.filter(Q(ativo=True) | Q(pk=self.instance.filme_id))
        self.fields["filme"].queryset = qs.order_by("titulo")
        self.fields["filme"].empty_label = None
