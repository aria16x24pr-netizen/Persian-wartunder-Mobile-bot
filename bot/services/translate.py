"""English -> Persian translation, with disk cache.

Primary backend: Groq (openai/gpt-oss-120b) via the bot's Secure Vault
connection (same surrogate route as the AI chat brain) — no daily word
quota like the free services. Fallback: MyMemory (free, no key). Each
chunk is translated once and cached forever, so backends are only spent
on genuinely new content. Failed chunks fall back to English so callers
never hang or end up empty-handed.
"""
import hashlib
import json
import logging
import os
import re
import sys
import time
import urllib.parse
import urllib.request

log = logging.getLogger(__name__)

CACHE_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "translations.json"
)
_cache: dict | None = None

# Circuit breaker: when the MyMemory backend is down/quota-dead, fail fast
# instead of hanging every request on timeouts.
_degraded_until: float = 0.0
_fail_streak: int = 0
_DEGRADED_COOLDOWN = 300  # seconds

# Groq gets a shorter cooldown: its failures are usually transient.
_groq_down_until: float = 0.0
_GROQ_COOLDOWN = 120  # seconds

_DYNCRED_PATH = "/opt/muse/skills/custom-connector-setup/bin"
_GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_ENABLED = os.getenv("AI_GROQ", "").strip() in ("1", "true", "yes")
GROQ_MODEL = os.getenv("AI_GROQ_MODEL", "openai/gpt-oss-120b")

_TRANSLATE_SYSTEM = (
    "You are a translator. Translate the user's English text into natural, "
    "fluent Persian (Farsi). Output ONLY the Persian translation — no "
    "explanations, no quotes, no markdown, no original text. Keep vehicle "
    "names, numbers, ranks and dates accurate."
)


def _load() -> dict:
    global _cache
    if _cache is None:
        try:
            with open(CACHE_FILE, encoding="utf-8") as f:
                _cache = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            _cache = {}
    return _cache


def _save() -> None:
    os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(_cache, f, ensure_ascii=False)


def _key(text: str) -> str:
    return hashlib.sha1(("en>" + text).encode("utf-8")).hexdigest()


def _looks_persian(text: str) -> bool:
    return sum("\u0600" <= c <= "\u06FF" for c in text) > len(text) * 0.3


# ---------------- Groq backend ----------------


def _groq_surrogate_header() -> dict:
    """Fetch the vault surrogate for custom.groq from authd (Bearer)."""
    if _DYNCRED_PATH not in sys.path:
        sys.path.insert(0, _DYNCRED_PATH)
    from dynamic_credentials import dynamic_credential_entry

    entry = dynamic_credential_entry("custom.groq")
    surrogate = str(entry.get("surrogate", "")).strip()
    if not surrogate.startswith("hsurr:"):
        raise RuntimeError("authd did not return a surrogate")
    return {"Authorization": f"Bearer {surrogate}"}


def _groq(text: str) -> str | None:
    global _groq_down_until
    if not GROQ_ENABLED or time.time() < _groq_down_until:
        return None
    try:
        import httpx

        kwargs: dict = {}
        proxy = os.getenv("HTTPS_PROXY") or os.getenv("https_proxy")
        if proxy:
            kwargs["proxy"] = proxy
        ca = os.getenv("SSL_CERT_FILE")
        kwargs["verify"] = ca or True
        payload = {
            "model": GROQ_MODEL,
            "temperature": 0.2,
            "reasoning_effort": "low",
            "messages": [
                {"role": "system", "content": _TRANSLATE_SYSTEM},
                {"role": "user", "content": text},
            ],
        }
        headers = _groq_surrogate_header()
        with httpx.Client(timeout=45, **kwargs) as client:
            r = client.post(_GROQ_URL, json=payload, headers=headers)
            r.raise_for_status()
            out = r.json()["choices"][0]["message"]["content"].strip()
    except Exception:
        log.warning("Groq translation failed; falling back", exc_info=True)
        _groq_down_until = time.time() + _GROQ_COOLDOWN
        return None
    out = out.strip().strip("`").strip()
    if not out or not _looks_persian(out):
        _groq_down_until = time.time() + _GROQ_COOLDOWN
        return None
    if out.strip().lower() == text.strip().lower():
        return None
    return out


# ---------------- MyMemory backend (fallback) ----------------


def _mymemory(text: str) -> str | None:
    global _fail_streak, _degraded_until
    url = (
        "https://api.mymemory.translated.net/get?q="
        + urllib.parse.quote(text)
        + "&langpair=en|fa"
    )
    for attempt in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read())
            break
        except Exception:
            log.warning("translation request failed (attempt %d)", attempt + 1)
            time.sleep(1)
    else:
        _note_failure()
        return None
    rd = data.get("responseData") or {}
    out = (rd.get("translatedText") or "").strip()
    status = str(data.get("responseStatus", ""))
    if not out or status != "200" or "MYMEMORY WARNING" in out.upper():
        _note_failure()
        return None
    # service sometimes echoes the source back -> treat as failure
    if out.strip().lower() == text.strip().lower():
        _note_failure()
        return None
    _fail_streak = 0
    return out


def _note_failure() -> None:
    global _fail_streak, _degraded_until
    _fail_streak += 1
    if _fail_streak >= 4:
        _degraded_until = time.time() + _DEGRADED_COOLDOWN
        _fail_streak = 0
        log.warning("translation backend degraded, cooling down %ds", _DEGRADED_COOLDOWN)


def _chunks(text: str, limit: int = 450) -> list[str]:
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    parts, cur = [], ""
    for s in sentences:
        if len(cur) + len(s) + 1 > limit and cur:
            parts.append(cur)
            cur = s
        else:
            cur = (cur + " " + s).strip()
    if cur:
        parts.append(cur)
    return parts or [text]


def _mymemory_chunk(text: str, cache: dict) -> tuple[str, bool]:
    """Translate one chunk via MyMemory sub-chunks; English fallback per piece."""
    out_parts = []
    full = True
    for sub in _chunks(text, 450):
        k = _key(sub)
        if k in cache:
            out_parts.append(cache[k])
            continue
        if time.time() < _degraded_until:
            full = False
            out_parts.append(sub)
            continue
        fa = _mymemory(sub)
        time.sleep(0.6)  # be gentle with the free quota
        if fa is None:
            full = False
            out_parts.append(sub)
            continue
        cache[k] = fa
        out_parts.append(fa)
    return " ".join(out_parts), full


def translate_to_fa(text: str) -> tuple[str, bool]:
    """Translate English text to Persian.

    Returns (text, fully_translated). Groq first (large chunks), MyMemory
    as fallback, English as last resort per chunk.
    """
    text = " ".join(text.split())
    if not text:
        return "", True
    # skip if already Persian/Arabic script heavy
    if sum("\u0600" <= c <= "\u06FF" for c in text) > len(text) * 0.5:
        return text, True
    cache = _load()
    out_parts = []
    full = True
    for chunk in _chunks(text, 1800):
        k = _key(chunk)
        if k in cache:
            out_parts.append(cache[k])
            continue
        fa = _groq(chunk)
        if fa is not None:
            cache[k] = fa
            out_parts.append(fa)
            continue
        sub_fa, sub_full = _mymemory_chunk(chunk, cache)
        if sub_full:
            cache[k] = sub_fa
        else:
            full = False
        out_parts.append(sub_fa)
    _save()
    return " ".join(out_parts), full
