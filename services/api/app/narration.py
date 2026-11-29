"""Multilingual output (Engine 8).

Instructions are rendered from structured checkpoints with fixed per-language templates, so
translation cannot reorder steps, swap left/right, rename landmarks or drop restrictions
(FR-039, NFR-005). Landmark names are kept exactly as stored. Templates were written for this
prototype and should be reviewed by native speakers before any pilot; they are not machine
translation output.
"""
LANGS = {"en": "English", "hi": "हिन्दी (Hindi)", "pa": "ਪੰਜਾਬੀ (Punjabi)", "hinglish": "Hinglish"}

T = {
    "en": {
        "start": "Start at {lm}{road}.", "road": " and take {road}",
        "turn_left": "At {lm}, turn left{road}.", "turn_right": "At {lm}, turn right{road}.",
        "continue_straight": "At {lm}, continue straight{road}.", "pass": "Continue past {lm}{road}.",
        "u_turn": "At {lm}, make a U-turn.", "arrive": "You have arrived at {lm}.",
        "after": "After about {d} metres, ", "community": " This part is a community-verified connection.",
        "allowed": "Verified for: {modes}.", "not_allowed": "Not verified for: {modes}.",
        "uncertain": "GPS signal is weak. Instructions are paused until your position is clear.",
        "reached": "You have reached checkpoint {n}: {lm}.", "next": "Next: {txt}",
        "off": "You seem to have left the route.", "drift": "Your position jumped. Checking again before giving directions.",
        "modes": {"walking": "walking", "bicycle": "bicycle", "motorbike": "motorbike", "car": "car"},
    },
    "hinglish": {
        "start": "{lm} se shuru karein{road}.", "road": " aur {road} lijiye",
        "turn_left": "{lm} pe left mudiye{road}.", "turn_right": "{lm} pe right mudiye{road}.",
        "continue_straight": "{lm} se seedha chaliye{road}.", "pass": "{lm} ke aage se seedha chaliye{road}.",
        "u_turn": "{lm} pe U-turn lijiye.", "arrive": "Aap {lm} pahunch gaye hain.",
        "after": "Lagbhag {d} metre ke baad, ", "community": " Yeh hissa community se verified rasta hai.",
        "allowed": "Verified: {modes}.", "not_allowed": "Verified nahi: {modes}.",
        "uncertain": "GPS signal kamzor hai. Position saaf hone tak directions ruki hain.",
        "reached": "Aap checkpoint {n} pe pahunch gaye: {lm}.", "next": "Agla: {txt}",
        "off": "Lagta hai aap raste se hat gaye hain.", "drift": "Location achanak badli. Directions se pehle dobara check kar rahe hain.",
        "modes": {"walking": "paidal", "bicycle": "cycle", "motorbike": "bike", "car": "car"},
    },
    "hi": {
        "start": "{lm} से शुरू करें{road}।", "road": " और {road} लें",
        "turn_left": "{lm} पर बाएं मुड़ें{road}।", "turn_right": "{lm} पर दाएं मुड़ें{road}।",
        "continue_straight": "{lm} से सीधे चलें{road}।", "pass": "{lm} के आगे से सीधे चलें{road}।",
        "u_turn": "{lm} पर यू-टर्न लें।", "arrive": "आप {lm} पहुंच गए हैं।",
        "after": "लगभग {d} मीटर के बाद, ", "community": " यह हिस्सा समुदाय द्वारा सत्यापित रास्ता है।",
        "allowed": "सत्यापित: {modes}।", "not_allowed": "सत्यापित नहीं: {modes}।",
        "uncertain": "GPS सिग्नल कमज़ोर है। स्थिति साफ़ होने तक निर्देश रुके हैं।",
        "reached": "आप चेकपॉइंट {n} पर पहुंच गए: {lm}।", "next": "अगला: {txt}",
        "off": "लगता है आप रास्ते से हट गए हैं।", "drift": "स्थान अचानक बदला। निर्देश देने से पहले फिर से जांच रहे हैं।",
        "modes": {"walking": "पैदल", "bicycle": "साइकिल", "motorbike": "बाइक", "car": "कार"},
    },
    "pa": {
        "start": "{lm} ਤੋਂ ਸ਼ੁਰੂ ਕਰੋ{road}।", "road": " ਅਤੇ {road} ਲਓ",
        "turn_left": "{lm} ਤੇ ਖੱਬੇ ਮੁੜੋ{road}।", "turn_right": "{lm} ਤੇ ਸੱਜੇ ਮੁੜੋ{road}।",
        "continue_straight": "{lm} ਤੋਂ ਸਿੱਧੇ ਚੱਲੋ{road}।", "pass": "{lm} ਤੋਂ ਅੱਗੇ ਸਿੱਧੇ ਚੱਲੋ{road}।",
        "u_turn": "{lm} ਤੇ ਯੂ-ਟਰਨ ਲਓ।", "arrive": "ਤੁਸੀਂ {lm} ਪਹੁੰਚ ਗਏ ਹੋ।",
        "after": "ਲਗਭਗ {d} ਮੀਟਰ ਬਾਅਦ, ", "community": " ਇਹ ਹਿੱਸਾ ਭਾਈਚਾਰੇ ਵੱਲੋਂ ਪ੍ਰਮਾਣਿਤ ਰਸਤਾ ਹੈ।",
        "allowed": "ਪ੍ਰਮਾਣਿਤ: {modes}।", "not_allowed": "ਪ੍ਰਮਾਣਿਤ ਨਹੀਂ: {modes}।",
        "uncertain": "GPS ਸਿਗਨਲ ਕਮਜ਼ੋਰ ਹੈ। ਸਥਿਤੀ ਸਾਫ਼ ਹੋਣ ਤੱਕ ਹਦਾਇਤਾਂ ਰੁਕੀਆਂ ਹਨ।",
        "reached": "ਤੁਸੀਂ ਚੈਕਪੁਆਇੰਟ {n} ਤੇ ਪਹੁੰਚ ਗਏ: {lm}।", "next": "ਅਗਲਾ: {txt}",
        "off": "ਲੱਗਦਾ ਹੈ ਤੁਸੀਂ ਰਸਤੇ ਤੋਂ ਹਟ ਗਏ ਹੋ।", "drift": "ਟਿਕਾਣਾ ਅਚਾਨਕ ਬਦਲਿਆ। ਹਦਾਇਤਾਂ ਤੋਂ ਪਹਿਲਾਂ ਦੁਬਾਰਾ ਜਾਂਚ ਰਹੇ ਹਾਂ।",
        "modes": {"walking": "ਪੈਦਲ", "bicycle": "ਸਾਈਕਲ", "motorbike": "ਬਾਈਕ", "car": "ਕਾਰ"},
    },
}


def lang_or_default(lang: str | None) -> str:
    return lang if lang in T else "en"


def instruction(cp: dict, lang: str, with_distance: bool = True) -> str:
    t = T[lang_or_default(lang)]
    action = cp.get("action") or cp.get("maneuver_type") or "pass"
    lm = cp.get("landmark") or cp.get("name") or "?"
    road = t["road"].format(road=cp["next_road"]) if cp.get("next_road") and action != "arrive" else ""
    text = t.get(action, t["pass"]).format(lm=lm, road=road)
    d = cp.get("distance_from_previous_m")
    if with_distance and d and action != "start":
        text = t["after"].format(d=int(round(d / 10.0) * 10)) + text[0].lower() + text[1:] if lang in ("en",) else \
            t["after"].format(d=int(round(d / 10.0) * 10)) + text
    if cp.get("via_community"):
        text += t["community"]
    return text


def narrate(checkpoints: list[dict], lang: str, verified_modes: list[str] | None = None,
            excluded_modes: list[str] | None = None) -> dict:
    lang = lang_or_default(lang)
    t = T[lang]
    lines = [{"sequence": cp.get("sequence", i + 1), "action": cp.get("action") or cp.get("maneuver_type"),
              "landmark": cp.get("landmark") or cp.get("name"), "text": instruction(cp, lang)}
             for i, cp in enumerate(checkpoints)]
    notes = []
    if verified_modes:
        notes.append(t["allowed"].format(modes=", ".join(t["modes"][m] for m in verified_modes)))
    if excluded_modes:
        notes.append(t["not_allowed"].format(modes=", ".join(t["modes"][m] for m in excluded_modes)))
    speech_lang = {"en": "en-IN", "hi": "hi-IN", "pa": "pa-IN", "hinglish": "hi-IN"}[lang]
    return {"language": lang, "speech_lang": speech_lang, "lines": lines, "notes": notes,
            "full_text": " ".join([l["text"] for l in lines] + notes),
            "renderer": "fixed per-language templates over structured checkpoints (no machine translation)"}


def message(key: str, lang: str, **kw) -> str:
    return T[lang_or_default(lang)][key].format(**kw)
