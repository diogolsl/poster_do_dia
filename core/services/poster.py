import hashlib
import io
from pathlib import Path

import requests
from django.conf import settings
from PIL import Image, ImageDraw, ImageFont, ImageOps

CANVAS_WIDTH = 400
CANVAS_HEIGHT = 600
CANVAS_SIZE = (CANVAS_WIDTH, CANVAS_HEIGHT)
TILE_WIDTH = CANVAS_WIDTH // 2
TILE_HEIGHT = CANVAS_HEIGHT // 3
TILE_POSITIONS = [
    (0, 0),
    (TILE_WIDTH, 0),
    (0, TILE_HEIGHT),
    (TILE_WIDTH, TILE_HEIGHT),
    (0, TILE_HEIGHT * 2),
    (TILE_WIDTH, TILE_HEIGHT * 2),
]

PALETTES = [
    ("#1b2a4a", "#e5a93c", "#4b7bec"),
    ("#102820", "#38b2ac", "#e5a93c"),
    ("#2d1b3d", "#d97706", "#a855f7"),
    ("#3b1c1c", "#f59e0b", "#ef4444"),
    ("#18222d", "#60a5fa", "#facc15"),
    ("#26221b", "#fb923c", "#fbbf24"),
    ("#14281d", "#4ade80", "#f59e0b"),
    ("#2b192e", "#f472b6", "#fbbf24"),
    ("#1f242d", "#f87171", "#93c5fd"),
    ("#282019", "#eab308", "#a16207"),
]


def _get_font(size: int = 28):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _open_fitted_image(source) -> Image.Image | None:
    try:
        with Image.open(source) as img:
            return ImageOps.fit(img.convert("RGB"), CANVAS_SIZE)
    except Exception:
        return None


def create_stylized_poster_image(seed_index: int, colors=None) -> Image.Image:
    """Gera um pôster geométrico de fallback sem revelar texto ou título."""
    bg_hex, accent_hex, secondary_hex = colors or PALETTES[seed_index % len(PALETTES)]
    img = Image.new("RGB", CANVAS_SIZE, bg_hex)
    draw = ImageDraw.Draw(img)

    for y in range(0, CANVAS_HEIGHT, 40):
        shade = 10 if (y // 40) % 2 == 0 else -10
        r = max(0, min(255, int(bg_hex[1:3], 16) + shade))
        g = max(0, min(255, int(bg_hex[3:5], 16) + shade))
        b = max(0, min(255, int(bg_hex[5:7], 16) + shade))
        draw.rectangle([(0, y), (CANVAS_WIDTH, y + 40)], fill=(r, g, b))

    draw.rectangle([(40, 40), (360, 560)], outline=accent_hex, width=6)
    draw.ellipse([(90, 140), (310, 360)], fill=secondary_hex, outline=accent_hex, width=5)
    draw.polygon([(40, 560), (200, 350), (360, 560)], fill=accent_hex)
    return img


def save_stylized_poster(dest_path: Path, seed_index: int):
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    create_stylized_poster_image(seed_index).save(dest_path, format="PNG")


def _resolve_local_path(poster_url: str) -> Path | None:
    if poster_url.startswith("/media/"):
        rel = poster_url[len("/media/") :].lstrip("/")
        media_root = Path(settings.MEDIA_ROOT).resolve()
        candidate = (media_root / rel).resolve()
        if media_root in candidate.parents or candidate == media_root:
            return candidate
    elif poster_url.startswith("/static/"):
        rel = poster_url[len("/static/") :].lstrip("/")
        for static_dir in settings.STATICFILES_DIRS:
            root = Path(static_dir).resolve()
            candidate = (root / rel).resolve()
            if root in candidate.parents and candidate.exists():
                return candidate
    return None


def load_poster_image(filme) -> Image.Image:
    poster_url = (filme.poster_url or "").strip()

    local_path = _resolve_local_path(poster_url)
    if local_path and local_path.exists():
        loaded = _open_fitted_image(local_path)
        if loaded:
            return loaded

    if poster_url.startswith(("http://", "https://")):
        cache_dir = Path(settings.MEDIA_ROOT) / "poster_cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(poster_url.encode("utf-8")).hexdigest()[:24]
        cached_path = cache_dir / f"{digest}.png"

        if cached_path.exists():
            loaded = _open_fitted_image(cached_path)
            if loaded:
                return loaded

        try:
            response = requests.get(poster_url, timeout=5)
            response.raise_for_status()
            fitted = _open_fitted_image(io.BytesIO(response.content))
            if fitted:
                fitted.save(cached_path, format="PNG")
                return fitted
        except Exception:
            pass

    return create_stylized_poster_image(filme.id or 0)


def render_masked_poster(filme, partes_reveladas: int) -> bytes:
    """Retorna os bytes PNG do pôster com apenas as partes liberadas visíveis."""
    partes_reveladas = max(1, min(6, int(partes_reveladas)))
    img = load_poster_image(filme).copy()
    draw = ImageDraw.Draw(img)
    font = _get_font(size=28)

    for idx, (x, y) in enumerate(TILE_POSITIONS, start=1):
        if idx > partes_reveladas:
            box = [(x, y), (x + TILE_WIDTH - 1, y + TILE_HEIGHT - 1)]
            draw.rectangle(box, fill="#181c24", outline="#2e3440", width=2)
            label = f"{idx:02d}"
            bbox = draw.textbbox((0, 0), label, font=font)
            tx = x + (TILE_WIDTH - (bbox[2] - bbox[0])) // 2
            ty = y + (TILE_HEIGHT - (bbox[3] - bbox[1])) // 2
            draw.text((tx, ty), label, fill="#8b95a7", font=font)

    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()
