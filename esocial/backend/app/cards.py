"""Post cards drawn by eSocial: a doctor's profile and an equipment update, 1080 x 1080.

The layouts follow the two cards Marketing sent as specimens on 18/12/2026. They are close to them, not copies: the
typeface is Liberation Sans (same widths as Arial) and partner logos come from the brand kit in the library.
"""
import io
import os
import unicodedata

from PIL import Image, ImageDraw, ImageFont, ImageOps

SIZE = 1080
NAVY, DEEP, BLUE, WHITE = (16, 52, 94), (27, 117, 187), (6, 159, 236), (255, 255, 255)
HERE = os.path.dirname(__file__)
KINDS = ("doctor", "equipment")
FOCUS = {"top": 0.0, "center": 0.5, "bottom": 1.0}


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(os.path.join(HERE, "fonts", "LiberationSans-Bold.ttf" if bold else "LiberationSans-Regular.ttf"), size)


def caps(text: str) -> str:
    """Greek capitals carry no accent: ΧΡΗΣΤΟΣ, not ΧΡΉΣΤΟΣ. The diaeresis stays."""
    up = unicodedata.normalize("NFD", text.upper())
    return unicodedata.normalize("NFC", "".join(c for c in up if c != "\u0301"))


def _open(data: bytes) -> Image.Image:
    im = Image.open(io.BytesIO(data))
    if im.width * im.height > 80_000_000:
        raise ValueError("The picture is too large")
    return ImageOps.exif_transpose(im)


def _wrap(d: ImageDraw.ImageDraw, text: str, font, width: int, max_lines: int, spacing: float = 0) -> list[str]:
    width = int(width / (1 + spacing / max(font.size * 0.55, 1)))  # letter-spaced text runs wider than it measures
    lines: list[str] = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split():
            test = (cur + " " + word).strip()
            if d.textlength(test, font=font) <= width or not cur:
                cur = test
            else:
                lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        while lines[-1] and d.textlength(lines[-1] + "…", font=font) > width:
            lines[-1] = lines[-1][:-1]
        lines[-1] += "…"
    return lines


def _fit(d, text: str, size: int, bold: bool, width: int, max_lines: int, floor: int = 26, spacing: float = 0):
    """The largest size, from `size` down, at which the text fits the width in the lines allowed."""
    while True:
        f = _font(size, bold)
        lines = _wrap(d, text, f, width, 99, spacing)
        if len(lines) <= max_lines or size <= floor:
            return f, _wrap(d, text, f, width, max_lines, spacing), int(size * 1.22)
        size -= 2


def _text(d, x: int, y: int, lines: list[str], font, fill, step: int, spacing: float = 0) -> int:
    for ln in lines:
        if spacing:
            cx = x
            for ch in ln:
                d.text((cx, y), ch, font=font, fill=fill)
                cx += d.textlength(ch, font=font) + spacing
        else:
            d.text((x, y), ln, font=font, fill=fill)
        y += step
    return y


def _paste_fit(card: Image.Image, logo: Image.Image, box: tuple[int, int, int, int], align: str = "center"):
    x0, y0, x1, y1 = box
    logo = logo.convert("RGBA")
    logo.thumbnail((x1 - x0, y1 - y0), Image.LANCZOS)
    x = x0 if align == "left" else x1 - logo.width if align == "right" else x0 + (x1 - x0 - logo.width) // 2
    card.alpha_composite(logo, (x, y0 + (y1 - y0 - logo.height) // 2))


def _logo(white: bool = False) -> Image.Image:
    return Image.open(os.path.join(HERE, "static", "okypy_logo_white.png" if white else "okypy_logo_full.png"))


def doctor(photo: bytes, f: dict, logos: list[bytes], focus: str = "top") -> Image.Image:
    """The photo fills the card; a pale panel across the bottom carries name, specialty, hospital and website."""
    card = ImageOps.fit(_open(photo).convert("RGB"), (SIZE, SIZE), Image.LANCZOS, centering=(0.5, FOCUS.get(focus, 0.0))).convert("RGBA")
    d = ImageDraw.Draw(card)
    _paste_fit(card, _logo(), (60, 50, 250, 240), "left")
    x, w = 150, 560 if logos else 820
    name_f, name_l, name_s = _fit(d, (f.get("prefix", "").strip() + " " + caps(f["name"])).strip(), 50, True, 820, 2, 34)
    spec_f, spec_l, spec_s = _fit(d, f.get("specialty", ""), 40, True, w, 2, 28)
    hosp_f, hosp_l, hosp_s = _fit(d, caps(f.get("hospital", "")), 30, False, w, 2, 22, 1.2)
    web_f = _font(28, True)
    h = 36 + len(name_l) * name_s + 6 + len(spec_l) * spec_s + 10 + len(hosp_l) * hosp_s + (14 + 40 if f.get("website") else 0) + 30
    top = SIZE - 90 - h
    panel = Image.new("RGBA", card.size, (0, 0, 0, 0))
    pd = ImageDraw.Draw(panel)
    pd.rectangle((66, top, SIZE - 66, top + h), fill=(255, 255, 255, 200))
    pd.rectangle((66, top, 88, top + h), fill=DEEP + (255,))
    card = Image.alpha_composite(card, panel)
    d = ImageDraw.Draw(card)
    y = _text(d, x, top + 36, name_l, name_f, NAVY, name_s) + 6
    y = _text(d, x, y, spec_l, spec_f, NAVY, spec_s) + 10
    y = _text(d, x, y, hosp_l, hosp_f, NAVY, hosp_s, 1.2) + 14
    if f.get("website"):
        d.text((x, y), f["website"], font=web_f, fill=DEEP)
    if logos:
        slot = 240 // len(logos[:2])
        for i, raw in enumerate(logos[:2]):
            _paste_fit(card, _open(raw), (SIZE - 90 - 240 + i * slot, top + h - 150, SIZE - 90 - 240 + (i + 1) * slot - 10, top + h - 20), "right")
    return card.convert("RGB")


def equipment(photo: bytes, f: dict, logos: list[bytes], focus: str = "center") -> Image.Image:
    """Headline top left, logo top right, the picture in the middle, the caption on blue, partner logos on a white strip."""
    strip = 170 if logos else 0
    card = Image.new("RGBA", (SIZE, SIZE), WHITE + (255,))
    px = card.load()
    body = SIZE - strip
    for yy in range(body):  # white at the top, the deep blue of the logo at the bottom
        t = max(0.0, (yy / body - 0.12) / 0.88) ** 1.6
        col = tuple(int(WHITE[i] + (DEEP[i] - WHITE[i]) * t) for i in range(3)) + (255,)
        for xx in range(SIZE):
            px[xx, yy] = col
    d = ImageDraw.Draw(card)
    _paste_fit(card, _logo(), (SIZE - 60 - 210, 40, SIZE - 60, 220), "right")
    head = [p.strip() for p in f.get("headline", "").split("\n") if p.strip()] or [""]
    h1, l1, s1 = _fit(d, head[0], 78, True, 740, 1, 44)
    y = _text(d, 68, 78, l1, h1, NAVY, s1)
    if len(head) > 1:
        h2, l2, s2 = _fit(d, " ".join(head[1:]), 46, True, 740, 1, 30)
        y = _text(d, 68, y - 6, l2, h2, NAVY, s2)
    el_f, el_l, el_s = _fit(d, f.get("caption_el", ""), 38, True, SIZE - 136, 3, 28)
    en_f, en_l, en_s = _fit(d, caps(f.get("caption_en", "")), 26, False, SIZE - 136, 2, 20, 1.5)
    text_h = len(el_l) * el_s + (10 + len(en_l) * en_s if f.get("caption_en") else 0)
    text_top = body - 44 - text_h
    box = (110, max(y + 16, 236), SIZE - 110, text_top - 28)
    im = _open(photo).convert("RGBA")
    if f.get("cover"):
        im = ImageOps.fit(im, (box[2] - box[0], box[3] - box[1]), Image.LANCZOS, centering=(0.5, FOCUS.get(focus, 0.5)))
    _paste_fit(card, im, box)
    d = ImageDraw.Draw(card)
    y = _text(d, 68, text_top, el_l, el_f, WHITE, el_s)
    if f.get("caption_en"):
        _text(d, 68, y + 10, en_l, en_f, WHITE, en_s, 1.5)
    if logos:
        n = len(logos[:3])
        slot = (SIZE - 120) // n
        for i, raw in enumerate(logos[:3]):
            _paste_fit(card, _open(raw), (60 + i * slot + 20, body + 30, 60 + (i + 1) * slot - 20, SIZE - 30))
    return card.convert("RGB")


def render(kind: str, photo: bytes, fields: dict, logos: list[bytes], focus: str = "") -> Image.Image:
    if kind == "doctor":
        return doctor(photo, fields, logos, focus or "top")
    if kind == "equipment":
        return equipment(photo, fields, logos, focus or "center")
    raise ValueError("Unknown card")


def png(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def jpeg(im: Image.Image, side: int = 720) -> bytes:
    im = im.copy()
    im.thumbnail((side, side), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def alt_text(kind: str, f: dict) -> str:
    if kind == "doctor":
        who = ", ".join(x for x in ((f.get("prefix", "") + " " + f["name"]).strip(), f.get("specialty", ""), f.get("hospital", "")) if x)
        return f"Κάρτα προφίλ: {who}. Φωτογραφία του γιατρού με το λογότυπο του ΟΚΥπΥ."
    return f"Κάρτα «{' '.join(f.get('headline', '').split())}»: {f.get('caption_el', '')}. Φωτογραφία με το λογότυπο του ΟΚΥπΥ."
