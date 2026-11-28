"""
Lead Generation — Email images
Logo, client logos and project photos, resized and converted for email.

Drop files into these folders; they are resized automatically on send:
    templates/assets/logo.png     logo with white lettering, transparent, for the black header
    templates/assets/hero.jpg     photo behind the logo and headline, darkened automatically
    templates/assets/clients/     client logos   (png, jpg, webp)
    templates/assets/portfolio/   project photos shown full width (see PHOTOS for which file goes where)

Images go inside each email as inline attachments (src="cid:..."), so they
show without hosting them anywhere. WebP is converted to PNG/JPEG because
Outlook for Windows can't display it.
"""

import io
import os
import base64
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

BASE_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = Path(os.getenv("EMAIL_ASSETS_DIR", BASE_DIR / "templates" / "assets"))
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}

# Pixel sizes are ~2x the displayed size so images stay sharp on phones
LOGO_WIDTH = 400            # shown at 200px
CLIENT_TILE = (216, 224)    # shown at 106x110, 5 per row (2 on phones): black rounded card
CLIENT_PADDING = (20, 28)
CARD_RADIUS = 20
CARD_FILL = (17, 17, 17, 255)
CARD_OUTLINE = (58, 58, 58, 255)
LIGHTEN_BELOW = 95          # on black cards, logo pixels darker than this (luminance) turn white
HERO_SIZE = (1200, 1040)    # shown at 600x520 behind the hero text, cropped to fit
HERO_DARKEN = 0.58          # black layer opacity over the hero photo (lower = more photo shows)

# Full-width project photos, in email order: template key -> (file in portfolio/,
# pixel size = 2x the shown size, NEST logo corner or None, pixels cut off the top
# after fitting to that size).
# intro* sit above the hero, outro* below the footer.
PHOTOS = {
    "intro1": ("IMG04259.jpg", HERO_SIZE, "right", 66),   # shown at 600x487
    "intro2": ("IMG04385.jpg", HERO_SIZE, None, 0),
    "outro1": ("IMG01676.jpg", (1200, 1200), None, 0),    # portrait photo cropped square
    "outro2": ("IMG04715.jpg", (1200, 800), None, 0),
}
PHOTO_LOGO_WIDTH = 220      # shown at 110px
PHOTO_LOGO_MARGIN = 36      # shown at 18px from the top and side edges
PHOTO_SHADE = 0.55          # darkest point of the shade behind the logo, so it reads on bright skies

# Mail apps in dark mode recolor the email's backgrounds and text but never its images.
# So the client logos sit on black cards that are part of the image, and their dark
# lettering is turned white so it reads on black in every mode.


@dataclass
class EmailImage:
    cid: str
    data: bytes
    subtype: str    # png | jpeg
    alt: str

    @property
    def filename(self) -> str:
        return f"{self.cid}.{'jpg' if self.subtype == 'jpeg' else 'png'}"


def _png(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def _jpeg(im: Image.Image, quality: int = 78) -> bytes:
    if im.mode != "RGB":
        background = Image.new("RGB", im.size, "white")
        background.paste(im, mask=im.convert("RGBA").split()[-1])
        im = background
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=quality, optimize=True, progressive=True)
    return buf.getvalue()


def _alt_from_filename(path: Path) -> str:
    name = re.sub(r"^\d+[-_ ]", "", path.stem)          # "01-tower" -> "tower"
    return re.sub(r"[-_]+", " ", name).strip().title()


def _image_files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.suffix.lower() in IMAGE_EXTS)


def _lighten_dark_parts(im: Image.Image) -> Image.Image:
    """Turn dark pixels white (keeps alpha and bright/colored parts), for logos on black.

    Only for logos with a transparent background: a logo with its own solid background
    (e.g. a dark square with light text) is already readable and is left alone.
    """
    alpha = im.getchannel("A")
    if alpha.getextrema()[0] == 255:            # fully opaque: has its own background
        return im
    px = im.load()
    for y in range(im.height):
        for x in range(im.width):
            r, g, b, a = px[x, y]
            if a and 0.299 * r + 0.587 * g + 0.114 * b < LIGHTEN_BELOW:
                px[x, y] = (255, 255, 255, a)
    return im


def _card(path: Path, size: tuple, padding: tuple) -> bytes:
    """The image at path, fitted inside padding and centered on a black rounded card."""
    w, h = size
    logo = Image.open(path).convert("RGBA")
    logo.thumbnail((w - 2 * padding[0], h - 2 * padding[1]), Image.LANCZOS)
    logo = _lighten_dark_parts(logo)
    card = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(card).rounded_rectangle(
        (0, 0, w - 1, h - 1), CARD_RADIUS, fill=CARD_FILL, outline=CARD_OUTLINE)
    card.alpha_composite(logo, ((w - logo.width) // 2, (h - logo.height) // 2))
    return _png(card)


def _logo() -> EmailImage | None:
    """NEST logo with white lettering (transparent background), for the black header."""
    path = ASSETS_DIR / "logo.png"
    if not path.exists():
        return None
    im = Image.open(path).convert("RGBA")
    im.thumbnail((LOGO_WIDTH, LOGO_WIDTH), Image.LANCZOS)
    return EmailImage("logo", _png(im), "png", "NEST")


def _client(path: Path, index: int) -> EmailImage:
    """Client logo on a black card, readable on light and dark backgrounds."""
    return EmailImage(f"client{index}", _card(path, CLIENT_TILE, CLIENT_PADDING), "png",
                      _alt_from_filename(path))


def _hero() -> EmailImage | None:
    """Hero background: the photo cropped to the hero's shape with a black layer baked in.

    The darkening is part of the image (not CSS), so white text stays readable in every
    mail app, and apps that can't show background images just fall back to solid black.
    """
    path = ASSETS_DIR / "hero.jpg"
    if not path.exists():
        return None
    im = ImageOps.fit(ImageOps.exif_transpose(Image.open(path)).convert("RGB"), HERO_SIZE, Image.LANCZOS)
    im = Image.blend(im, Image.new("RGB", HERO_SIZE, (17, 17, 17)), HERO_DARKEN)
    return EmailImage("hero", _jpeg(im, quality=72), "jpeg", "")


def _corner_shade(size: tuple, corner: str) -> Image.Image:
    """Black layer that fades out from the top-left/right corner (an L mask's worth of alpha)."""
    small_w, small_h = 60, round(60 * size[1] / size[0])
    mask = Image.new("L", (small_w, small_h))
    reach = small_w * 0.55
    for y in range(small_h):
        for x in range(small_w):
            d = ((x / reach) ** 2 + (y / (reach * 0.7)) ** 2) ** 0.5
            mask.putpixel((x, y), round(255 * PHOTO_SHADE * max(0.0, 1 - d) ** 1.5))
    if corner == "right":
        mask = ImageOps.mirror(mask)
    return mask.resize(size, Image.BILINEAR)


def _photo(key: str, filename: str, size: tuple, logo_corner: str | None,
           cut_top: int) -> EmailImage | None:
    path = ASSETS_DIR / "portfolio" / filename
    if not path.exists():
        return None
    im = ImageOps.exif_transpose(Image.open(path))      # respect phone rotation
    im = ImageOps.fit(im.convert("RGB"), size, Image.LANCZOS, centering=(0.5, 0.45))
    if cut_top:
        im = im.crop((0, cut_top, im.width, im.height))
        size = im.size
    logo_path = ASSETS_DIR / "logo.png"
    if logo_corner and logo_path.exists():
        # The logo is part of the photo: no background-image support needed, and
        # dark mode never recolors it.
        im.paste((17, 17, 17), (0, 0, *size), _corner_shade(size, logo_corner))
        logo = Image.open(logo_path).convert("RGBA")
        logo.thumbnail((PHOTO_LOGO_WIDTH, PHOTO_LOGO_WIDTH), Image.LANCZOS)
        x = size[0] - logo.width - PHOTO_LOGO_MARGIN if logo_corner == "right" else PHOTO_LOGO_MARGIN
        im.paste(logo, (x, PHOTO_LOGO_MARGIN), logo)
    return EmailImage(key, _jpeg(im, quality=74), "jpeg", "NEST")


@lru_cache(maxsize=1)
def load_email_images() -> dict:
    """{"logo", "hero": EmailImage|None, "clients": [...], "photos": {key: EmailImage}}
    — built once per run."""
    photos = {key: img for key, spec in PHOTOS.items() if (img := _photo(key, *spec))}
    return {
        "logo": _logo(),    # footer (and the hero, if the first photo is missing)
        "hero": _hero(),
        "clients": [_client(p, i) for i, p in enumerate(_image_files(ASSETS_DIR / "clients"))],
        "photos": photos,
    }


def all_images(images: dict) -> list[EmailImage]:
    """Flat list of every image, for attaching to an email."""
    singles = [images[k] for k in ("logo", "hero") if images.get(k)]
    return singles + images["clients"] + list(images["photos"].values())


def template_images(images: dict, preview: bool = False) -> dict:
    """Template variables for the images.

    Sending: src is "cid:<id>" (matches the inline attachment).
    Preview: src is a data: URI, so the preview file opens anywhere on its own.
    (Never send data: URIs — Gmail blocks them.)
    """
    def src(img: EmailImage) -> str:
        if not preview:
            return f"cid:{img.cid}"
        return f"data:image/{img.subtype};base64,{base64.b64encode(img.data).decode()}"

    return {
        "logo_src": src(images["logo"]) if images["logo"] else "",
        "hero_src": src(images["hero"]) if images.get("hero") else "",
        "clients": [{"src": src(c), "alt": c.alt} for c in images["clients"]],
        "photos": {key: src(img) for key, img in images["photos"].items()},
    }
