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


def create_stylized_poster_image(seed_index: int, colors=None) -> Image.Image:
    """Gera um pôster artístico geométrico sem revelar texto ou título."""
    bg_hex, accent_hex, secondary_hex = colors or PALETTES[seed_index % len(PALETTES)]
    img = Image.new("RGB", CANVAS_SIZE, bg_hex)
    draw = ImageDraw.Draw(img)

    variant = seed_index % 5
    # Faixas sutis de fundo para diferenciar cada quadrante 1/6
    for y in range(0, CANVAS_HEIGHT, 40):
        shade = 10 if (y // 40) % 2 == 0 else -10
        r = max(0, min(255, int(bg_hex[1:3], 16) + shade))
        g = max(0, min(255, int(bg_hex[3:5], 16) + shade))
        b = max(0, min(255, int(bg_hex[5:7], 16) + shade))
        draw.rectangle([(0, y), (CANVAS_WIDTH, y + 40)], fill=(r, g, b))

    if variant == 0:
        # Órbita espacial / planeta
        draw.ellipse([(60, 80), (340, 360)], fill=secondary_hex, outline=accent_hex, width=5)
        draw.arc([(20, 180), (380, 290)], start=15, end=195, fill=accent_hex, width=8)
        draw.polygon([(40, 560), (200, 380), (360, 560)], fill=accent_hex)
        for sx, sy in [(50, 50), (330, 70), (90, 420), (310, 440), (200, 40)]:
            draw.ellipse([(sx - 4, sy - 4), (sx + 4, sy + 4)], fill="#f8fafc")
    elif variant == 1:
        # Chuva digital / colunas
        for x in range(25, CANVAS_WIDTH, 45):
            h = 180 + ((x * 7 + seed_index * 31) % 340)
            draw.rectangle([(x, 40), (x + 16, h)], fill=accent_hex)
            draw.rectangle([(x + 2, h + 14), (x + 14, h + 44)], fill=secondary_hex)
        draw.ellipse([(120, 220), (280, 380)], outline="#f8fafc", width=5)
    elif variant == 2:
        # Geometria arquitetônica
        draw.polygon([(0, 600), (200, 90), (400, 600)], fill=secondary_hex)
        draw.rectangle([(135, 190), (265, 520)], fill=bg_hex, outline=accent_hex, width=6)
        draw.ellipse([(160, 240), (240, 320)], fill=accent_hex)
    elif variant == 3:
        # Horizonte neon
        draw.ellipse([(90, 120), (310, 340)], fill=accent_hex)
        for y in range(240, 350, 18):
            draw.rectangle([(80, y), (320, y + 7)], fill=bg_hex)
        draw.rectangle([(0, 380), (400, 600)], fill=secondary_hex)
        draw.polygon([(60, 540), (170, 390), (280, 540)], fill=bg_hex)
    else:
        # Moldura simétrica de cinema
        draw.rectangle([(40, 40), (360, 560)], outline=accent_hex, width=6)
        draw.rectangle([(80, 90), (320, 510)], outline=secondary_hex, width=5)
        draw.ellipse([(120, 210), (280, 370)], fill=accent_hex)
        draw.polygon([(200, 110), (270, 210), (130, 210)], fill=secondary_hex)
        draw.polygon([(200, 490), (270, 370), (130, 370)], fill=secondary_hex)

    return img


def save_stylized_poster(dest_path: Path, seed_index: int):
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    img = create_stylized_poster_image(seed_index)
    img.save(dest_path, format="PNG")


def _resolve_local_path(poster_url: str) -> Path | None:
    if poster_url.startswith("/media/"):
        rel = poster_url[len("/media/") :].lstrip("/")
        candidate = (Path(settings.MEDIA_ROOT) / rel).resolve()
        if Path(settings.MEDIA_ROOT).resolve() in candidate.parents or candidate == Path(settings.MEDIA_ROOT).resolve():
            return candidate
    elif poster_url.startswith("/static/"):
        rel = poster_url[len("/static/") :].lstrip("/")
        for static_dir in settings.STATICFILES_DIRS:
            candidate = (Path(static_dir) / rel).resolve()
            if Path(static_dir).resolve() in candidate.parents and candidate.exists():
                return candidate
    return None


def load_poster_image(filme) -> Image.Image:
    poster_url = (filme.poster_url or "").strip()

    local_path = _resolve_local_path(poster_url)
    if local_path and local_path.exists():
        try:
            with Image.open(local_path) as img:
                return ImageOps.fit(img.convert("RGB"), CANVAS_SIZE)
        except Exception:
            pass

    if poster_url.startswith(("http://", "https://")):
        cache_dir = Path(settings.MEDIA_ROOT) / "poster_cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(poster_url.encode("utf-8")).hexdigest()[:24]
        cached_path = cache_dir / f"{digest}.png"

        if cached_path.exists():
            try:
                with Image.open(cached_path) as img:
                    return ImageOps.fit(img.convert("RGB"), CANVAS_SIZE)
            except Exception:
                pass

        try:
            response = requests.get(poster_url, timeout=5)
            response.raise_for_status()
            with Image.open(io.BytesIO(response.content)) as img:
                fitted = ImageOps.fit(img.convert("RGB"), CANVAS_SIZE)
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
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            tx = x + (TILE_WIDTH - tw) // 2
            ty = y + (TILE_HEIGHT - th) // 2
            draw.text((tx, ty), label, fill="#8b95a7", font=font)

    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()
