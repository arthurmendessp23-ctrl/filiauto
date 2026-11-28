"""Vitrine Moderna, deterministic composition preserving original product pixels."""
from io import BytesIO
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageStat

FORMATS = {"square": (1080, 1080), "portrait": (1080, 1350), "story": (1080, 1920)}
RENDER_VERSION = "filiauto-2026-11-19-families-v4"
FONT = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
FONT_BOLD = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")


def font(size, bold=False):
    path = FONT_BOLD if bold else FONT
    if not path.exists():
        path = Path("C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf")
    return ImageFont.truetype(str(path), size)


def product_image(data,*,stored=False):
    # A validated JPEG can become >5 MB when normalized losslessly to private PNG.
    # Public input retains its limit; only authorized internal files use this bound.
    maximum=64*1024*1024 if stored else 5_000_000
    if not 0 < len(data) <= maximum:
        raise ValueError("Envie uma imagem de até 5 MB.")
    try:
        with Image.open(BytesIO(data)) as photo:
            if photo.width * photo.height > 16_000_000 or photo.format not in {"JPEG", "PNG", "WEBP"}:
                raise ValueError("Use JPG, PNG ou WebP de até 16 megapixels.")
            photo.load()
            return ImageOps.exif_transpose(photo).convert("RGBA")
    except (OSError, Image.DecompressionBombError) as error:
        raise ValueError("Não foi possível abrir essa imagem.") from error


def remove_edge_background(photo):
    # Conservative optional white-edge cutout. The original asset is never overwritten.
    probe = photo.copy()
    sample = photo.convert('RGB').resize((80,80))
    # White/transparent products need a conservative photographic fallback.
    if sum(min(pixel)<190 for pixel in sample.getdata()) < 320:
        return photo
    if min(ImageStat.Stat(photo.convert("RGB").resize((1, 1))).mean) > 250:
        return photo
    for point in ((0, 0), (photo.width - 1, 0), (0, photo.height - 1), (photo.width - 1, photo.height - 1)):
        if min(probe.getpixel(point)[:3]) > 235:
            ImageDraw.floodfill(probe, point, (255, 255, 255, 0), thresh=66)
    bbox = probe.getbbox()
    if not bbox or (bbox[2] - bbox[0]) * (bbox[3] - bbox[1]) < photo.width * photo.height * .12:
        return photo
    return probe.crop(bbox)


def wrapped(draw, text, face, width, lines=2):
    result, current = [], ""
    for word in text.split():
        candidate = (current + " " + word).strip()
        if draw.textlength(candidate, font=face) <= width or not current:
            current = candidate
        else:
            result.append(current)
            current = word
    result.append(current)
    if len(result) > lines:
        result = result[:lines]
        while draw.textlength(result[-1] + "…", font=face) > width:
            result[-1] = result[-1][:-1]
        result[-1] += "…"
    return result


def scene_envelope(size, box, radius):
    """A continuous falloff outside the photo; every pixel inside stays opaque."""
    mask = Image.new('L', size, 0)
    draw = ImageDraw.Draw(mask)
    x, y, right, bottom = box
    for distance in range(radius, 0, -4):
        strength = round(255 * (1-distance/radius) ** 2)
        draw.rectangle((x-distance,y-distance,right+distance-1,bottom+distance-1),fill=strength)
    draw.rectangle((x,y,right-1,bottom-1),fill=255)
    return mask


def extended_scene(fitted, size, position):
    """Extend edge colors outside the photograph; no crop or alteration inside it."""
    width, height = size
    x, y = position
    strip = Image.new("RGBA", (width, fitted.height))
    if x:
        strip.alpha_composite(fitted.crop((0, 0, 1, fitted.height)).resize((x, fitted.height)), (0, 0))
    strip.alpha_composite(fitted, (x, 0))
    right = width - x - fitted.width
    if right:
        strip.alpha_composite(fitted.crop((fitted.width - 1, 0, fitted.width, fitted.height)).resize((right, fitted.height)),
                              (x + fitted.width, 0))
    scene = Image.new("RGBA", size)
    scene.alpha_composite(strip, (0, y))
    if y:
        scene.alpha_composite(strip.crop((0, 0, width, 1)).resize((width, y)), (0, 0))
    remaining = height - y - fitted.height
    if remaining:
        scene.alpha_composite(strip.crop((0, fitted.height - 1, width, fitted.height)).resize((width, remaining)),
                              (0, y + fitted.height))
    # Smooth only the extended scenery, then restore the complete sharp source on top.
    # This avoids stretching photographic texture or touching any product pixel.
    mask = scene_envelope(size, (x,y,x+fitted.width,y+fitted.height), 36)
    scene = Image.composite(scene,scene.filter(ImageFilter.GaussianBlur(70)),mask)
    scene.alpha_composite(fitted, (x, y))
    return scene


def render(product, photo, format_name, remove_background=False):
    from .models import ArtConfig
    config=product.get('art_config') or ArtConfig().model_dump()
    if config.get('studio'):
        from .studio_art import render as compose
        return compose(product,photo,format_name,remove_background)
    conditions=product.get('conditions') or {}
    classic=ArtConfig.model_validate(config)==ArtConfig() and not conditions.get('previous_price_cents') and not conditions.get('coupon_code')
    if classic:from .art_v3 import render as compose
    else:from .art_families import render as compose
    return compose(product, photo, format_name, remove_background)
