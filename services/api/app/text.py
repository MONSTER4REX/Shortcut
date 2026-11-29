"""Text normalisation shared by landmark matching and extraction. Keeps Devanagari/Gurmukhi."""
import re
import unicodedata

_PUNCT = re.compile(r"[^\w\sऀ-ॿ਀-੿]", re.UNICODE)


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text or "").lower()
    text = text.replace("़", "")  # drop nukta so बाज़ार == बाजार
    text = _PUNCT.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()
