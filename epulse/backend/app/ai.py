"""The assistant. It rewrites the report's summary paragraphs in management language; it never supplies a figure.

Set up as in eFinance and eSocial: POST <address>/v1/messages with x-api-key, through AI_PROXY when set. The key and
model can also be typed on the Data sources screen. Without a key the rule-written text is used and the report says so.
NOT TESTED from the SHSO server.

What is sent: aggregated figures and page titles only. No visitor-level data exists in ePulse to send.
"""
import json
import re

import httpx

from . import insights, vault
from .config import settings

REPORT_KEYS = ["performance", "audience", "services", "appointments", "seo", "marketing", "revenue", "website"]
SYSTEM = (
    "You write for the senior management of the State Health Services Organisation of Cyprus (SHSO / ΟΚΥπΥ), a public "
    "healthcare provider. You are given findings that were computed from website data, each with its evidence. "
    "Explain what they mean for management: public access to services, service utilisation, quality, and income from "
    "paid services where relevant. Rules: use only numbers that appear in the evidence, copied exactly; add no new "
    "facts; never suggest encouraging unnecessary healthcare use; never infer anything about a person's health; call "
    "a hypothesis a hypothesis; no promotional language. Greek is written in the monotonic system, in natural "
    "institutional Greek, not translated English. Return only JSON."
)


def _num_variants(v) -> set[str]:
    out = set()
    for d in (0, 1, 2):
        s = f"{v:.{d}f}"
        out |= {s, s.replace(".", ","), f"{v:,.{d}f}", f"{v:,.{d}f}".replace(",", "§").replace(".", ",").replace("§", ".")}
    return out


def unsupported_numbers(text: str, allowed) -> list[str]:
    """Numbers in the text that are not in the evidence. Small counts (0 to 12) and years are let through."""
    ok = set()
    for v in allowed:
        ok |= _num_variants(abs(v))
    bad = []
    for tok in re.findall(r"\d[\d.,]*\d|\d", text):
        tok = tok.rstrip(".,")
        plain = tok.replace(".", "").replace(",", "")
        if tok in ok or (plain.isdigit() and (int(plain) <= 12 or 2000 <= int(plain) <= 2100) and len(tok) == len(plain)):
            continue
        bad.append(tok)
    return bad


def _call(db, system: str, user: str, max_tokens: int = 3000) -> str:
    key = vault.get(db, "ai_key") or settings.gateway_key
    url = settings.gateway_url or ("https://api.anthropic.com" if key else "")
    if not key:
        raise RuntimeError("No assistant key is saved. Type the Anthropic key in the field above, press Save, then test again")
    if not url.startswith(("http://", "https://")):
        raise RuntimeError("CLAUDE_GATEWAY_URL in /etc/epulse/epulse.env must start with https:// (or be left empty)")
    model = vault.get(db, "ai_model") or settings.gateway_model
    r = httpx.post(url + "/v1/messages", timeout=120, proxy=settings.ai_proxy or None, trust_env=not settings.ai_proxy,
                   headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                   json={"model": model, "max_tokens": max_tokens, "system": system, "messages": [{"role": "user", "content": user}]})
    r.raise_for_status()
    return "".join(b.get("text", "") for b in r.json().get("content", [])).strip()


def available(db) -> bool:
    return bool(vault.get(db, "ai_key") or settings.gateway_key)


def narrate(db, payload: dict, lang: str) -> dict:
    """{"engine": "claude" | "rules", "summary": str, "implications": {key: str}, "rejected": [...]}"""
    base = {"engine": "rules", "summary": payload["summary"][lang], "implications": {}, "rejected": []}
    if not available(db):
        return base
    brief = {s: [{"title": i["title"][lang], "basis": i["basis"], "priority": i["priority"],
                  "evidence": [{"what": e["label"][lang], "value": e["value"], "unit": e["unit"]} for e in i["evidence"]]} for i in items]
             for s, items in payload["sections"].items()}
    shape = {"summary": "executive summary, 120 to 180 words", "implications": {k: "2 or 3 sentences" for k in REPORT_KEYS}}
    ask = (f"Language: {'Greek' if lang == 'el' else 'English'}. Period: {payload['period']['start']} to {payload['period']['end']}.\n"
           f"{'These figures are DEMO DATA, not real measurements: say so in the first sentence.' if payload['demo'] else ''}\n"
           f"Findings with evidence:\n{json.dumps(brief, ensure_ascii=False)}\n\n"
           f"Return JSON: {json.dumps(shape, ensure_ascii=False)}")
    try:
        raw = _call(db, SYSTEM, ask)
        data = json.loads(raw[raw.index("{"): raw.rindex("}") + 1])
    except Exception as e:  # the report must still come out
        return {**base, "rejected": [f"assistant unavailable: {type(e).__name__}"]}
    allowed, out = insights.facts(payload), dict(base)
    bad = unsupported_numbers(str(data.get("summary", "")), allowed)
    if data.get("summary") and not bad:
        out["summary"], out["engine"] = data["summary"], "claude"
    elif bad:
        out["rejected"].append("summary: " + ", ".join(bad[:5]))
    for k in REPORT_KEYS:
        t = str((data.get("implications") or {}).get(k, "")).strip()
        if not t:
            continue
        bad = unsupported_numbers(t, allowed)
        if bad:
            out["rejected"].append(f"{k}: " + ", ".join(bad[:5]))
        else:
            out["implications"][k] = t
            out["engine"] = "claude"
    return out


def test(db) -> str:
    return _call(db, "Answer in one short sentence.", "Reply with the words: ePulse connection works.", 50)
