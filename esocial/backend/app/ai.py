"""Writing assistant. Only ever talks to the SHSO Claude Gateway (never a public AI service).

Without CLAUDE_GATEWAY_URL a stub answers so the screens can be tested. The assistant only
suggests: nothing it returns is saved or sent without a person pressing the button.
Set up as in eFinance: POST <address>/v1/messages with x-api-key and anthropic-version, through AI_PROXY when set.
With a key and no address, the address is https://api.anthropic.com. NOT TESTED from the SHSO server.
"""
import base64
import io
import re

import httpx

from .config import settings

SYSTEM = (
    "You write social media text for the State Health Services Organisation of Cyprus (SHSO / ΟΚΥπΥ), "
    "a public healthcare provider. Greek is written in the monotonic system, in natural institutional "
    "Greek, not translated English. Never give medical advice, never mention a patient, never promise "
    "outcomes. Plain language. No emojis unless asked. Return only the requested text."
)
PROMPTS = {
    "draft": "Write a short Greek post about: {text}",
    "translate": "Translate this post to {target}. Keep the meaning and the tone:\n\n{text}",
    "shorten": "Shorten this post to at most {limit} characters, same language:\n\n{text}",
    "hashtags": "Suggest up to 5 hashtags (Greek and English mixed is fine) for this post, on one line:\n\n{text}",
    "summary": ("Rewrite these report findings as one short paragraph in {lang} for senior management. "
                "Keep every figure exactly as given and add nothing:\n\n{text}"),
    "check": ("Check this post before approval. List, one per line and in {lang}, any medical claim, personal "
              "or health data, tone problem, or wording that does not fit a public health provider. "
              "If there is nothing, answer exactly OK.\n\n{text}"),
    "reply": ("A member of the public wrote this comment under a post of the organisation. Draft a short, polite public "
              "reply in the language of the comment (two or three sentences). Thank them where it fits. Never give medical "
              "advice, never confirm that anyone is or was a patient, never ask for personal details in public; for a "
              "complaint or a personal case, invite them to contact the hospital's Patient Rights Office. A person will "
              "review and post the reply.\n\n{text}"),
    "tone": ("Each numbered text below is a public comment, post or news item about a public healthcare provider. "
             "Rate the tone of each one towards the provider. Answer one line per text and nothing else, in the form "
             "'number: positive', 'number: neutral' or 'number: negative'. A plain question or factual news is neutral. "
             "A complaint or criticism is negative. Thanks or praise is positive.\n\n{text}"),
    # the two below are sent together with the post's images, and only when the user asks for it
    "caption": ("The attached images belong to one social media post. Read the text in them and write a short "
                "Greek caption (two or three sentences) that introduces the post. Do not copy the text out in full. "
                "Do not name a patient or a relative.{text}"),
    "check_images": ("Check this post before approval, including the text inside the attached images. List, one per "
                     "line and in {lang}, any medical claim, personal or health data (names of patients or relatives "
                     "included), tone problem, or wording that does not fit a public health provider. Say whether "
                     "each point is in the caption or in an image. If there is nothing, answer exactly OK.{text}"),
}
IMAGE_ACTIONS = ("caption", "check_images")
MAX_IMAGES = 6
MEDICAL = re.compile(r"θεραπε|γιατρε|εγγυ|100%|σώζει|προλαμβάνει|cure|guarantee|prevents|saves lives|treats", re.I)


def _stub(action: str, text: str, **kw) -> str:
    if action == "draft":
        return f"[Δοκιμαστική απάντηση] {text.strip().capitalize()}. Μάθετε περισσότερα στο shso.org.cy."
    if action == "translate":
        return f"[Stub translation to {kw.get('target')}] {text}"
    if action == "shorten":
        lim = int(kw.get("limit", 280))
        return text if len(text) <= lim else text[: lim - 1].rsplit(" ", 1)[0] + "…"
    if action == "summary":
        return text
    if action == "hashtags":
        return "#ΟΚΥπΥ #Υγεία #SHSO"
    if action == "reply":
        return "[Δοκιμαστική απάντηση] Σας ευχαριστούμε για το σχόλιό σας. Για προσωπικά θέματα επικοινωνήστε με το Γραφείο Δικαιωμάτων Ασθενών του νοσοκομείου."
    if action == "tone":
        return ""  # no rating without the assistant: a keyword guess would mislead
    if action == "caption":
        return f"[Δοκιμαστική απάντηση] Ο βοηθός θα διάβαζε {kw.get('n_images', 0)} εικόνες και θα πρότεινε κείμενο."
    if action in ("check", "check_images"):
        el = kw.get("lang") == "Greek"
        if MEDICAL.search(text):
            return ("Πιθανός ιατρικός ισχυρισμός: ελέγξτε τη διατύπωση με τον Ιατρικό Διευθυντή." if el
                    else "Possible medical claim: check the wording with the Medical Director.")
        return "OK"
    raise ValueError(action)


def _jpeg(data: bytes) -> str:
    """One image as base64 JPEG, at most 1568 px on the long side: enough to read text, and small to send."""
    from PIL import Image

    im = Image.open(io.BytesIO(data))
    im = im.convert("RGB")
    im.thumbnail((1568, 1568))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode()


def run(action: str, text: str, images: list[bytes] | None = None, **kw) -> dict:
    if action not in PROMPTS:
        raise ValueError(action)
    images = (images or [])[:MAX_IMAGES] if action in IMAGE_ACTIONS else []
    if action in IMAGE_ACTIONS:
        text = f"\n\nCaption written so far:\n{text}" if text.strip() else ""
    if not settings.gateway_url:
        return {"text": _stub(action, text, n_images=len(images), **kw), "stub": True}
    prompt = PROMPTS[action].format(text=text, **kw)
    content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": _jpeg(b)}} for b in images]
    # as eFinance: the proxy, when set, is used for this call only
    r = httpx.post(settings.gateway_url + "/v1/messages", timeout=120 if images else 60, proxy=settings.ai_proxy or None, trust_env=not settings.ai_proxy,
                   headers={"x-api-key": settings.gateway_key, "anthropic-version": "2023-06-01"},
                   json={"model": settings.gateway_model, "max_tokens": 1024, "system": SYSTEM,
                         "messages": [{"role": "user", "content": content + [{"type": "text", "text": prompt}] if images else prompt}]})
    r.raise_for_status()
    return {"text": "".join(b.get("text", "") for b in r.json().get("content", [])).strip(), "stub": False}
