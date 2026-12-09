import logging
import time

import requests
from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

TMDB_API_BASE = "https://api.themoviedb.org/3"
DEFAULT_IMAGE_BASE = "https://image.tmdb.org/t/p/w500"
TMDB_TIMEOUT = (4, 8)


class TMDBError(Exception):
    def __init__(
        self,
        message: str = "Erro ao consultar a API externa da TMDB.",
        status_code: int = 502,
    ):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def _get_headers() -> dict:
    token = getattr(settings, "TMDB_READ_ACCESS_TOKEN", "").strip()
    if not token:
        raise TMDBError(
            "Token da TMDB não configurado no servidor. Preencha os dados manualmente.",
            status_code=503,
        )
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }


def _tmdb_get(path: str, params: dict | None = None) -> dict:
    url = f"{TMDB_API_BASE}{path}"
    headers = _get_headers()

    for attempt in range(2):
        started = time.monotonic()
        try:
            response = requests.get(
                url, headers=headers, params=params, timeout=TMDB_TIMEOUT
            )
        except requests.RequestException as exc:
            duration_ms = int((time.monotonic() - started) * 1000)
            logger.warning(
                "TMDB erro de conexão (%s) em %dms: %s",
                path,
                duration_ms,
                exc.__class__.__name__,
            )
            if attempt == 0:
                time.sleep(0.3)
                continue
            raise TMDBError(
                "Serviço externo temporariamente indisponível. Preencha os dados manualmente.",
                status_code=503,
            ) from exc

        duration_ms = int((time.monotonic() - started) * 1000)
        logger.info("TMDB GET %s -> %s (%dms)", path, response.status_code, duration_ms)

        if response.status_code == 200:
            try:
                return response.json()
            except ValueError as exc:
                raise TMDBError(
                    "Resposta inválida recebida da API externa da TMDB.",
                    status_code=502,
                ) from exc

        if response.status_code == 401:
            raise TMDBError(
                "Credencial da TMDB inválida ou expirada.", status_code=503
            )

        if response.status_code == 404:
            raise TMDBError(
                "Filme não encontrado na API externa da TMDB.", status_code=404
            )

        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After")
            if attempt == 0 and retry_after and retry_after.isdigit() and int(retry_after) <= 2:
                time.sleep(int(retry_after))
                continue
            raise TMDBError(
                "A API externa recebeu muitas solicitações. Aguarde um pouco e tente novamente.",
                status_code=503,
            )

        if 500 <= response.status_code < 600:
            if attempt == 0:
                time.sleep(0.3)
                continue
            raise TMDBError(
                "Serviço externo temporariamente indisponível. Preencha os dados manualmente.",
                status_code=503,
            )

        raise TMDBError(
            "Resposta inválida recebida da API externa da TMDB.", status_code=502
        )

    raise TMDBError(
        "Serviço externo temporariamente indisponível. Preencha os dados manualmente.",
        status_code=503,
    )


def get_image_base_url() -> str:
    cached = cache.get("tmdb_image_base_url")
    if cached:
        return cached
    try:
        data = _tmdb_get("/configuration")
        images = data.get("images") or {}
        base = images.get("secure_base_url") or images.get("base_url") or "https://image.tmdb.org/t/p/"
        sizes = images.get("poster_sizes") or []
        size = "w500" if "w500" in sizes else (sizes[-1] if sizes else "w500")
        result = f"{base.rstrip('/')}/{size}"
    except TMDBError:
        result = DEFAULT_IMAGE_BASE
    cache.set("tmdb_image_base_url", result, timeout=60 * 60 * 24)
    return result


def _build_poster_url(poster_path: str | None) -> str:
    if not poster_path:
        return ""
    return f"{get_image_base_url()}/{poster_path.lstrip('/')}"


def _extract_year(release_date: str | None) -> int | None:
    if release_date and len(release_date) >= 4 and release_date[:4].isdigit():
        return int(release_date[:4])
    return None


def search_movies(query: str) -> list[dict]:
    clean_query = query.strip()
    cache_key = f"tmdb_search:{clean_query.lower()}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    data = _tmdb_get("/search/movie", params={"query": clean_query, "language": "pt-BR"})
    results = [
        {
            "tmdb_id": item.get("id"),
            "titulo": item.get("title") or item.get("original_title") or "",
            "titulo_original": item.get("original_title") or "",
            "ano_lancamento": _extract_year(item.get("release_date")),
            "sinopse": item.get("overview") or "",
            "poster_url": _build_poster_url(item.get("poster_path")),
        }
        for item in (data.get("results") or [])[:10]
    ]

    cache.set(cache_key, results, timeout=60 * 10)
    return results


def get_movie_details(tmdb_id: int) -> dict:
    cache_key = f"tmdb_movie:{tmdb_id}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    data = _tmdb_get(
        f"/movie/{tmdb_id}",
        params={"language": "pt-BR", "append_to_response": "credits"},
    )

    crew = (data.get("credits") or {}).get("crew") or []
    directors = [
        person.get("name")
        for person in crew
        if person.get("job") == "Director" and person.get("name")
    ]
    generos = [
        g.get("name").strip() for g in (data.get("genres") or []) if g.get("name")
    ]

    details = {
        "tmdb_id": data.get("id"),
        "titulo": data.get("title") or data.get("original_title") or "",
        "titulo_original": data.get("original_title") or "",
        "ano_lancamento": _extract_year(data.get("release_date")),
        "diretor": ", ".join(dict.fromkeys(directors))[:160],
        "sinopse": data.get("overview") or "",
        "poster_url": _build_poster_url(data.get("poster_path")),
        "generos": generos,
    }

    cache.set(cache_key, details, timeout=60 * 60)
    return details
