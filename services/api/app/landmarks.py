"""Landmark intelligence (Engine 3): alias index, informal terms and contextual resolution.

Resolution never guesses: if a mention matches several landmarks it stays ambiguous and the
caller must ask the contributor. Unknown names stay unresolved with no coordinates.
"""
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Landmark, LandmarkAlias
from .text import normalize

# Informal generic terms (FR-026). They identify a landmark TYPE, not a specific place.
GENERIC_TERMS = {
    "temple": ["mandir", "मंदिर", "ਮੰਦਰ", "ਮੰਦਿਰ", "temple"],
    "chowk": ["chowk", "chauk", "चौक", "ਚੌਕ", "roundabout", "chauraha", "चौराहा"],
    "market": ["mandi", "मंडी", "ਮੰਡੀ"],
    "bus_stand": ["adda", "अड्डा", "ਅੱਡਾ"],
    "gurdwara": ["gurdwara", "gurudwara", "गुरुद्वारा", "ਗੁਰਦੁਆਰਾ"],
}
ORDINAL_PREFIX = {
    "pehla": 1, "pehle": 1, "pahla": 1, "pahle": 1, "first": 1, "पहला": 1, "पहले": 1, "ਪਹਿਲਾ": 1, "ਪਹਿਲੇ": 1,
    "dusra": 2, "doosra": 2, "dusre": 2, "second": 2, "दूसरा": 2, "दूसरे": 2, "ਦੂਜਾ": 2, "ਦੂਜੇ": 2,
    "teesra": 3, "tisra": 3, "third": 3, "तीसरा": 3, "ਤੀਜਾ": 3,
}
# Words that introduce a named place we may not know yet ("Gupta dairy", "Verma medical store").
PLACE_NOUNS = ["medical store", "medical", "chemist", "store", "dukaan", "dukan", "shop", "dairy", "dhaba",
               "school", "hospital", "bakery", "kiryana", "karyana", "hotel", "park", "दुकान", "डेयरी", "ਦੁਕਾਨ"]
FILLERS = {"ek", "koi", "woh", "wo", "vo", "us", "uss", "that", "the", "a", "kuch", "um", "uh", "hmm",
           "inaudible", "unclear", "noise", "ke", "ki", "ka", "se", "wali", "wala", "waali", "bagal", "paas",
           "saamne", "samne", "near", "next", "to", "at", "from", "baad", "and", "aur", "phir", "fir",
           "then", "pe", "par", "tak", "lo", "lena", "jao", "jana", "zzclause"}


@dataclass
class Mention:
    start: int
    end: int
    text: str
    kind: str  # known|ambiguous|ordinal|unknown_named|unclear
    landmark_id: str | None = None
    canonical: str | None = None
    landmark_type: str | None = None
    candidates: list[dict] = field(default_factory=list)
    ordinal: int | None = None


class LandmarkIndex:
    def __init__(self, db: Session):
        rows = db.execute(select(LandmarkAlias, Landmark).join(Landmark, Landmark.id == LandmarkAlias.landmark_id)).all()
        self.aliases: list[tuple[str, Landmark]] = sorted(
            ((a.normalized_name, lm) for a, lm in rows), key=lambda t: -len(t[0]))
        self.by_id = {lm.id: lm for _, lm in self.aliases}
        self.by_type: dict[str, list[Landmark]] = {}
        for lm in self.by_id.values():
            self.by_type.setdefault(lm.landmark_type, []).append(lm)

    @staticmethod
    def describe(lm: Landmark) -> dict:
        return {"landmark_id": lm.id, "name": lm.canonical_name, "type": lm.landmark_type,
                "lat": lm.lat, "lng": lm.lng, "node_id": lm.node_id, "verification_status": lm.verification_status}

    def resolve_name(self, text: str) -> list[Landmark]:
        """All landmarks whose alias appears in text (longest alias wins)."""
        t = f" {normalize(text)} "
        hits = []
        for alias, lm in self.aliases:
            if f" {alias} " in t and lm not in hits:
                hits.append(lm)
                t = t.replace(f" {alias} ", "  ")
        return hits

    def match_candidates(self, answer: str, candidates: list[dict]) -> list[Landmark]:
        """Pick among clarification options by distinctive words ("Shiv wala" -> Shiv Mandir)."""
        hits = [h for h in self.resolve_name(answer) if h.id in {c["landmark_id"] for c in candidates}]
        if hits:
            return hits
        generic = {w for ws in GENERIC_TERMS.values() for w in ws} | FILLERS | {"wala", "wali", "waala", "vala"}
        words = set(normalize(answer).split()) - generic
        out = []
        for c in candidates:
            lm = self.by_id.get(c["landmark_id"])
            names = [a for a, l in self.aliases if l is lm]
            tokens = {w for n in names for w in n.split()} - generic
            if words & tokens:
                out.append(lm)
        return out

    def find_mentions(self, text: str) -> list[Mention]:
        """Scan normalised text for known aliases, generic terms, ordinals and unknown names."""
        t = normalize(text)
        padded = f" {t} "
        taken = [False] * len(padded)
        mentions: list[Mention] = []

        def free(s: int, e: int) -> bool:
            return not any(taken[s:e])

        def mark(s: int, e: int):
            for i in range(s, e):
                taken[i] = True

        # 1) known aliases, longest first
        for alias, lm in self.aliases:
            needle = f" {alias} "
            pos = padded.find(needle)
            while pos != -1:
                s, e = pos + 1, pos + 1 + len(alias)
                if free(s, e):
                    # a generic-only alias such as "market" is fine: it is unique in this pilot index
                    mentions.append(Mention(s, e, alias, "known", lm.id, lm.canonical_name, lm.landmark_type))
                    mark(s, e)
                pos = padded.find(needle, pos + 1)
        # 2) generic terms, optionally with an ordinal in front ("pehle chowk")
        for ltype, words in GENERIC_TERMS.items():
            for w in words:
                needle = f" {w} "
                pos = padded.find(needle)
                while pos != -1:
                    s, e = pos + 1, pos + 1 + len(w)
                    if free(s, e):
                        before = padded[:s].split()
                        ordinal = ORDINAL_PREFIX.get(before[-1]) if before else None
                        if ordinal:
                            s = s - len(before[-1]) - 1
                            mentions.append(Mention(s, e, padded[s:e], "ordinal", landmark_type=ltype, ordinal=ordinal))
                        else:
                            cands = self.by_type.get(ltype, [])
                            if len(cands) == 1:
                                lm = cands[0]
                                mentions.append(Mention(s, e, w, "known", lm.id, lm.canonical_name, ltype))
                            else:
                                mentions.append(Mention(s, e, w, "ambiguous", landmark_type=ltype,
                                                        candidates=[self.describe(c) for c in cands]))
                        mark(s, e)
                    pos = padded.find(needle, pos + 1)
        # 3) unknown named places: "<name words> medical store"
        for noun in sorted(PLACE_NOUNS, key=len, reverse=True):
            needle = f" {noun} "
            pos = padded.find(needle)
            while pos != -1:
                s, e = pos + 1, pos + 1 + len(noun)
                if free(s, e):
                    words = padded[:s].split()
                    name_words = []
                    for w in reversed(words[-2:]):
                        if w in FILLERS or w.isdigit():
                            break
                        name_words.insert(0, w)
                    ns = s - len(" ".join(name_words)) - 1 if name_words else s
                    if name_words and not free(ns, s):
                        name_words = []
                    if name_words:
                        name = " ".join(name_words + [noun])
                        ns = padded.rfind(name, 0, e)
                        mentions.append(Mention(ns, e, name, "unknown_named", canonical=name.title(),
                                                landmark_type="shop"))
                        mark(ns, e)
                    else:
                        mentions.append(Mention(s, e, noun, "unclear", landmark_type="shop"))
                        mark(s, e)
                pos = padded.find(needle, pos + 1)
        # positions are relative to the padded string; shift back by one for the normalised text
        for m in mentions:
            m.start -= 1
            m.end -= 1
        return sorted(mentions, key=lambda m: m.start)
