"""Speech intelligence (Engine 1): provider abstraction with honest status reporting.

Wispr Flow adapter follows the documented REST API (api-docs.wisprflow.ai, read 2026-11-29):
  POST {WISPR_API_BASE}/api   Authorization: Bearer <API key>
  body: {"audio": <base64 16 kHz WAV>, "language": [ISO 639-1...], "context": {...}}
  200:  {"id", "text", "detected_language", "total_time", "generated_tokens"}
The docs' sample request and OpenAPI block differ on whether language/context sit at the top
level or inside the deprecated "properties" object; we send the documented top-level form.
This adapter has NOT been exercised against the live service from this repository (no key).

Sarvam adapter targets the Sarvam speech-to-text REST endpoint. It is also unvalidated without
a key and is disclosed as such. The browser Web Speech API path runs in the client and is
reported by the client as provider "browser_web_speech".
"""
import base64

import httpx

from . import config

WISPR_LANGS = {"hi": "hi", "en": "en", "pa": "pa", "hinglish": "hi"}
SARVAM_LANGS = {"hi": "hi-IN", "en": "en-IN", "pa": "pa-IN", "hinglish": "hi-IN"}


class ProviderUnavailable(Exception):
    pass


def status() -> dict:
    return {
        "wispr_flow": {
            "configured": bool(config.WISPR_API_KEY),
            "message": "Wispr Flow key set (server side)." if config.WISPR_API_KEY else "WISPR_API_KEY not set",
            "validated_live": False,
            "docs": "https://api-docs.wisprflow.ai/introduction",
        },
        "sarvam": {
            "configured": bool(config.SARVAM_API_KEY),
            "message": "Sarvam key set (server side)." if config.SARVAM_API_KEY else "SARVAM_API_KEY not set",
            "validated_live": False,
        },
        "browser_web_speech": {"configured": True, "message": "Runs in the browser (vendor speech service); "
                               "availability depends on browser. Disclosed as the provider when used."},
        "typed_text": {"configured": True, "message": "Manual text fallback, always available."},
        "llm_extraction": {"configured": bool(config.ANTHROPIC_API_KEY and config.LLM_MODEL),
                           "message": f"LLM extraction with {config.LLM_MODEL}"
                           if config.ANTHROPIC_API_KEY and config.LLM_MODEL
                           else ("LLM_MODEL not set: rule-based extractor in use" if config.ANTHROPIC_API_KEY
                                 else "ANTHROPIC_API_KEY not set: rule-based extractor in use")},
    }


def _check_wav(audio: bytes):
    if len(audio) > 25 * 1024 * 1024:
        raise ValueError("Audio exceeds 25 MB.")
    if len(audio) < 1000 or audio[:4] != b"RIFF" or audio[8:12] != b"WAVE":
        raise ValueError("Expected a non-empty 16 kHz WAV recording.")


def transcribe_wispr(audio: bytes, language: str, vocabulary: list[str]) -> dict:
    if not config.WISPR_API_KEY:
        raise ProviderUnavailable("WISPR_API_KEY not set")
    _check_wav(audio)
    body = {"audio": base64.b64encode(audio).decode(), "language": [WISPR_LANGS.get(language, "hi")],
            "context": {"app": {"name": "Shortcut", "type": "other"}, "dictionary_context": vocabulary}}
    r = httpx.post(f"{config.WISPR_API_BASE}/api", json=body, timeout=30,
                   headers={"Authorization": f"Bearer {config.WISPR_API_KEY}"})
    if r.status_code != 200:
        detail = r.json().get("detail") if r.headers.get("content-type", "").startswith("application/json") else r.text[:200]
        raise ProviderUnavailable(f"Wispr Flow returned {r.status_code}: {detail}")
    data = r.json()
    return {"text": data.get("text", ""), "detected_language": data.get("detected_language"),
            "provider": "wispr_flow", "provider_request_id": data.get("id"), "processing_ms": data.get("total_time")}


def transcribe_sarvam(audio: bytes, language: str) -> dict:
    if not config.SARVAM_API_KEY:
        raise ProviderUnavailable("SARVAM_API_KEY not set")
    _check_wav(audio)
    r = httpx.post("https://api.sarvam.ai/speech-to-text", timeout=30,
                   headers={"api-subscription-key": config.SARVAM_API_KEY},
                   files={"file": ("audio.wav", audio, "audio/wav")},
                   data={"language_code": SARVAM_LANGS.get(language, "hi-IN")})
    if r.status_code != 200:
        raise ProviderUnavailable(f"Sarvam returned {r.status_code}: {r.text[:200]}")
    data = r.json()
    return {"text": data.get("transcript", ""), "detected_language": data.get("language_code"), "provider": "sarvam"}


def transcribe(audio: bytes, language: str, provider: str, vocabulary: list[str]) -> dict:
    """provider: 'wispr_flow' | 'sarvam' | 'auto' (Wispr first, then disclosed Sarvam fallback)."""
    errors = []
    order = ["wispr_flow", "sarvam"] if provider == "auto" else [provider]
    for p in order:
        try:
            res = transcribe_wispr(audio, language, vocabulary) if p == "wispr_flow" else transcribe_sarvam(audio, language)
            if not res["text"].strip():
                raise ProviderUnavailable(f"{p} returned an empty transcript (silence or noise?)")
            res["fallback_used"] = bool(errors)
            res["errors"] = errors
            return res
        except ProviderUnavailable as e:
            errors.append(str(e))
    raise ProviderUnavailable("; ".join(errors))
