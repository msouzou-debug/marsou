"""Writing assistant. Only ever talks to the SHSO Claude Gateway (never a public AI service).

Without CLAUDE_GATEWAY_URL a stub answers so the screens can be tested. The assistant only
suggests: nothing it returns is saved or sent without a person pressing the button.
Set up as in eFinance: POST <address>/v1/messages with x-api-key and anthropic-version, through AI_PROXY when set.
With a key and no address, the address is https://api.anthropic.com. NOT TESTED from the SHSO server.
"""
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
}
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
    if action == "check":
        el = kw.get("lang") == "Greek"
        if MEDICAL.search(text):
            return ("Πιθανός ιατρικός ισχυρισμός: ελέγξτε τη διατύπωση με τον Ιατρικό Διευθυντή." if el
                    else "Possible medical claim: check the wording with the Medical Director.")
        return "OK"
    raise ValueError(action)


def run(action: str, text: str, **kw) -> dict:
    if action not in PROMPTS:
        raise ValueError(action)
    if not settings.gateway_url:
        return {"text": _stub(action, text, **kw), "stub": True}
    # as eFinance: the proxy, when set, is used for this call only
    r = httpx.post(settings.gateway_url + "/v1/messages", timeout=60, proxy=settings.ai_proxy or None, trust_env=not settings.ai_proxy,
                   headers={"x-api-key": settings.gateway_key, "anthropic-version": "2023-06-01"},
                   json={"model": settings.gateway_model, "max_tokens": 1024, "system": SYSTEM,
                         "messages": [{"role": "user", "content": PROMPTS[action].format(text=text, **kw)}]})
    r.raise_for_status()
    return {"text": "".join(b.get("text", "") for b in r.json().get("content", [])).strip(), "stub": False}
