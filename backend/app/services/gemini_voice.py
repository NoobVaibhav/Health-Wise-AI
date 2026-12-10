import base64
import logging

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)
MAX_AUDIO_BYTES = 10 * 1024 * 1024


def gemini_voice_is_configured() -> bool:
    return bool(get_settings().gemini_api_key)


async def transcribe_audio(audio: bytes, mime_type: str, language: str) -> str:
    settings = get_settings()
    if not settings.gemini_api_key:
        raise RuntimeError("Gemini voice is not configured.")
    if not audio:
        raise ValueError("No audio was recorded.")
    if len(audio) > MAX_AUDIO_BYTES:
        raise ValueError("The voice recording is too large.")

    language_name = {"hi": "Hindi", "mr": "Marathi"}.get(language, "English")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent"
    prompt = (
        f"Transcribe this {language_name} speech exactly as spoken. "
        "Return only the transcript text, with no explanation or punctuation added beyond what is audible."
    )
    payload = {
        "contents": [{"role": "user", "parts": [
            {"text": prompt},
            {"inline_data": {"mime_type": mime_type, "data": base64.b64encode(audio).decode("ascii")}},
        ]}],
    }
    try:
        async with httpx.AsyncClient(timeout=45) as client:
            response = await client.post(
                url,
                headers={"x-goog-api-key": settings.gemini_api_key, "content-type": "application/json"},
                json=payload,
            )
            response.raise_for_status()
        data = response.json()
        parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
        text = " ".join(str(part.get("text", "")).strip() for part in parts if part.get("text")).strip()
        if not text:
            raise RuntimeError("Gemini returned no transcript.")
        return text
    except (httpx.HTTPError, KeyError, IndexError, ValueError, RuntimeError) as exc:
        logger.warning("Gemini transcription failed (error_type=%s)", type(exc).__name__)
        raise RuntimeError("Voice transcription is unavailable.") from exc
