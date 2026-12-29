"""2-Pass Whole-Book Dramatic Cast & Inciso Splitter for LeoraAudiobooks (Voces del Libro Engine).

Pass 1: Scans all chapters of the book to build a consistent character cast (names + kinship/titles + gender)
        and assigns a DISTINCT real neural voice to every character.
Pass 2: Splits every paragraph into atomic speech chunks so narrator incisos ('—preguntó Elena—')
        and narrative framing are read by the Narrator while dialogues/quotes are read by each character's own voice.
"""
from __future__ import annotations

from pathlib import Path
import re
import sys

from .neural_bridge import list_neural_voices
from .sound_catalog import detect_paragraph_sfx, detect_scene_mood

SPEAKER_COLORS = ("#38BDF8", "#F472B6", "#34D399", "#A78BFA", "#FB923C", "#FACC15", "#2DD4BF", "#F87171")

_VERBS = (
    r"dijo|pregunt[óo]|respondi[óo]|susurr[óo]|exclam[óo]|explic[óo]|murmur[óo]|grit[óo]|"
    r"a[ñn]adi[óo]|contest[óo]|dec[íi]a|replic[óo]|interrumpi[óo]|musit[óo]|orden[óo]|"
    r"coment[óo]|afirm[óo]|asegur[óo]|insisti[óo]|repiti[óo]|sonri[óo]|ri[óo]|solloz[óo]|pens[óo]"
)
_SPEAKER_ATTR_RE = re.compile(
    rf"\b(?:{_VERBS})\s+(?:(?:el|la|un|una|su|mi)\s+)?"
    r"((?:(?:don|do[ñn]a|maestro|maestra|capit[áa]n|doctor|doctora|padre|madre|abuelo|abuela|bisabuela|t[íi]o|t[íi]a|hermano|hermana|se[ñn]or|se[ñn]ora|rey|reina|viejo|anciano|anciana)\s+)?"
    r"[A-ZÁÉÍÓÚÑ][a-záéíóúñ]{2,18}|(?:madre|padre|abuela|abuelo|bisabuela|maestro|maestra|capit[áa]n|doctor|doctora|anciano|anciana|joven|ni[ñn]o|ni[ñn]a|mujer|hombre|viejo|chica|chico)(?:\s+de\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]{2,16})?)",
    re.UNICODE,
)
_PRE_SPEAKER_RE = re.compile(
    rf"([A-ZÁÉÍÓÚÑ][a-záéíóúñ]{{2,18}})\s+(?:{_VERBS})\b",
    re.UNICODE,
)
_QUOTE_SPLIT_RE = re.compile(r"(«[^»]{2,}»|“[^”]{2,}”|\"[^\"]{2,}\")")
_DASH_START_RE = re.compile(r"^\s*[—–\-]\s*")
_FEM_HINTS = (
    "elena", "sofía", "sofia", "maría", "maria", "ana", "clara", "laura", "isabel", "abuela",
    "bisabuela", "madre", "mamá", "dama", "reina", "carmen", "lucía", "lucia", "valeria",
    "camila", "hermana", "tía", "doña", "señora", "mujer", "niña", "chica", "anciana", "doctora", "maestra",
)
_ELDER_HINTS = ("abuelo", "abuela", "bisabuela", "anciano", "anciana", "viejo", "maestro", "don ", "doña ")


def list_studio_voices() -> list[dict]:
    """Return full live catalog of Aitana neural voices via shared neural_bridge."""
    voices = list_neural_voices()
    if not voices:
        voices = [
            {"id": "supertonic:M1", "engine": "supertonic", "voice": "M1", "gender": "M", "label": "Leo"},
            {"id": "supertonic:F1", "engine": "supertonic", "voice": "F1", "gender": "F", "label": "Sofía"},
            {"id": "supertonic:M2", "engine": "supertonic", "voice": "M2", "gender": "M", "label": "Mateo"},
            {"id": "supertonic:F2", "engine": "supertonic", "voice": "F2", "gender": "F", "label": "Valeria"},
        ]
    return voices


def _normalize_speaker(raw: str) -> str:
    clean = " ".join(str(raw or "").strip().split())
    clean = re.sub(r"^(?:el|la|un|una|su|mi)\s+", "", clean, flags=re.IGNORECASE).strip(" ,.;:!?")
    if not clean:
        return ""
    return clean[0].upper() + clean[1:]


def _infer_gender_role(name: str) -> tuple[str, str]:
    low = name.lower()
    is_elder = any(h in low for h in _ELDER_HINTS)
    is_fem = any(h in low for h in _FEM_HINTS) or (low.split()[-1].endswith("a") and low.split()[-1] not in ("luca", "borja", "garcía", "poeta", "guardia"))
    if is_fem:
        return "F", ("elder_female" if is_elder else "female")
    return "M", ("elder" if is_elder else "male")


def _pick_auto_voice(voices: list[dict], gender: str, used_ids: set[str], slot: int) -> str:
    pool = [v for v in voices if (v.get("gender") or "M").upper() == gender]
    if not pool:
        pool = voices
    for v in pool:
        if v["id"] not in used_ids:
            return str(v["id"])
    return str(pool[slot % len(pool)]["id"])


def _detect_attributed_speaker(text: str) -> str:
    m = _SPEAKER_ATTR_RE.search(text)
    if m:
        return _normalize_speaker(m.group(1))
    m2 = _PRE_SPEAKER_RE.search(text)
    if m2:
        return _normalize_speaker(m2.group(1))
    return ""


def _split_dash_dialogue_and_incisos(para: str, speaker: str) -> list[tuple[str, str]]:
    """Split '—Hola —dijo Elena sonriendo—. Ven conmigo.' into [(Elena, Hola), (Narrador, dijo Elena sonriendo.), (Elena, Ven conmigo.)]."""
    body = _DASH_START_RE.sub("", para).strip()
    parts = [p.strip() for p in re.split(r"\s*[—–]\s*", body) if p.strip()]
    if len(parts) <= 1:
        return [(speaker, body)]
    chunks: list[tuple[str, str]] = []
    for i, part in enumerate(parts):
        # Odd segments inside Spanish em-dash dialogue are narrator incisos (e.g. 'preguntó Elena...')
        if i % 2 == 1:
            chunks.append(("Narrador", part.lstrip(".,;: ")))
        else:
            txt = part.lstrip(". ")
            if txt:
                chunks.append((speaker, txt))
    return chunks or [(speaker, body)]


def _split_quoted_dialogue(para: str, speaker: str) -> list[tuple[str, str]]:
    """Split narrative + «quoted dialogue» into alternating Narrador and character chunks."""
    pieces = _QUOTE_SPLIT_RE.split(para)
    chunks: list[tuple[str, str]] = []
    for piece in pieces:
        p = piece.strip()
        if not p:
            continue
        if _QUOTE_SPLIT_RE.fullmatch(p):
            inner = p[1:-1].strip()
            if inner:
                chunks.append((speaker, inner))
        else:
            chunks.append(("Narrador", p))
    return chunks or [("Narrador", para)]


def analyze_book_and_chapter_cast(
    all_chapters: list[dict],
    chapter_index: int,
    narrator_voice_id: str = "",
    narrator_pitch: float = 0.0,
    cast_overrides: dict[str, dict] | None = None,
    book_analysis: dict | None = None,
) -> tuple[list[dict], dict[str, dict]]:
    """2-Pass whole-book cast discovery + pre-analyzed AI profiles + inciso-aware dramatic segmentation."""
    voices = list_studio_voices()
    overrides = cast_overrides or {}
    analysis = book_analysis or {}
    alias_map: dict[str, str] = {str(k).lower(): str(v) for k, v in (analysis.get("alias_map") or {}).items()}
    ai_profiles: dict[str, dict] = analysis.get("cast_profiles") or {}

    default_narr = narrator_voice_id or (ai_profiles.get("Narrador", {}).get("voice_id")) or (voices[0]["id"] if voices else "supertonic:M1")
    used_voice_ids: set[str] = {default_narr}

    n_ai = ai_profiles.get("Narrador", {})
    n_ov = overrides.get("Narrador", {})
    cast: dict[str, dict] = {
        "Narrador": {
            "name": str(n_ai.get("name") or "Narrador"),
            "color": SPEAKER_COLORS[0],
            "gender": str(n_ai.get("gender") or "M"),
            "role": "narrator",
            "role_desc": str(n_ai.get("role_desc") or ""),
            "voice_id": str(n_ov.get("voice_id") or n_ai.get("voice_id") or default_narr),
            "pitch": float(n_ov.get("pitch", n_ai.get("pitch", narrator_pitch))),
            "speed": float(n_ov.get("speed", n_ai.get("speed", 1.0))),
            "lines": 0,
        }
    }
    char_order: list[str] = []

    # Seed pre-analyzed whole-book characters first so AI gender, aliases, voices & pitch tiers apply immediately
    for cname, prof in ai_profiles.items():
        if cname == "Narrador":
            continue
        ov = overrides.get(cname, {})
        vid = str(ov.get("voice_id") or prof.get("voice_id") or default_narr)
        used_voice_ids.add(vid)
        cast[cname] = {
            "name": cname,
            "color": str(prof.get("color") or SPEAKER_COLORS[(len(char_order) + 1) % len(SPEAKER_COLORS)]),
            "gender": str(prof.get("gender") or "M"),
            "role": str(prof.get("role") or ("female" if prof.get("gender") == "F" else "male")),
            "role_desc": str(prof.get("role_desc") or ""),
            "voice_id": vid,
            "pitch": float(ov.get("pitch", prof.get("pitch", 0.0))),
            "speed": float(ov.get("speed", prof.get("speed", 1.0))),
            "lines": 0,
        }
        char_order.append(cname)

    def _canonical(raw_name: str) -> str:
        low = raw_name.strip().lower()
        if low in alias_map:
            return alias_map[low]
        for tok in low.split():
            if tok in alias_map:
                return alias_map[tok]
        return raw_name

    def _register(name: str) -> dict:
        cname = _canonical(name)
        if cname in cast:
            return cast[cname]
        gender, role = _infer_gender_role(cname)
        slot = len(char_order) + 1
        ov = overrides.get(cname, {})
        pool = [v for v in voices if (v.get("gender") or "M").upper() == gender] or voices
        vid = str(ov.get("voice_id") or _pick_auto_voice(voices, gender, used_voice_ids, slot))
        tier = slot // max(1, len(pool))
        pitch_tiers = (0.0, -1.4, 1.2, -2.2, 1.9)
        used_voice_ids.add(vid)
        default_pitch = (-1.2 if "elder" in role else 0.0) + pitch_tiers[tier % len(pitch_tiers)]
        default_speed = 0.93 if "elder" in role else (1.03 if gender == "F" else 0.98)
        entry = {
            "name": cname,
            "color": SPEAKER_COLORS[slot % len(SPEAKER_COLORS)],
            "gender": gender,
            "role": role,
            "role_desc": "",
            "voice_id": vid,
            "pitch": round(float(ov.get("pitch", default_pitch)), 1),
            "speed": float(ov.get("speed", default_speed)),
            "lines": 0,
        }
        cast[cname] = entry
        char_order.append(cname)
        return entry

    # PASS 1: Only scan for extra names if no AI analysis was supplied yet
    if not ai_profiles:
        for ch in all_chapters:
            for para in ch.get("paragraphs", []):
                found = _detect_attributed_speaker(str(para or ""))
                if found and found != "Narrador":
                    _register(found)

    # PASS 2: Segment active chapter with inciso splitting & turn alternation
    active_paras = all_chapters[chapter_index].get("paragraphs", []) if 0 <= chapter_index < len(all_chapters) else []
    segments: list[dict] = []
    last_char = ""
    prev_char = ""

    for idx, para in enumerate(active_paras):
        clean = str(para or "").strip()
        is_dash = bool(_DASH_START_RE.match(clean))
        has_quote = bool(_QUOTE_SPLIT_RE.search(clean))
        is_dialog = is_dash or has_quote

        speaker = "Narrador"
        if is_dialog:
            found = _detect_attributed_speaker(clean)
            if found:
                canon_found = _canonical(found)
                if canon_found != last_char:
                    prev_char = last_char
                speaker = canon_found
                last_char = canon_found
            elif last_char and prev_char and prev_char != last_char:
                speaker = prev_char
                prev_char, last_char = last_char, speaker
            elif last_char:
                other = next((c for c in char_order if c != last_char), "")
                speaker = other or last_char
                prev_char, last_char = last_char, speaker
            else:
                speaker = char_order[0] if char_order else "Personaje 1"
                last_char = speaker

        if is_dash:
            raw_chunks = _split_dash_dialogue_and_incisos(clean, speaker)
        elif has_quote:
            raw_chunks = _split_quoted_dialogue(clean, speaker)
        else:
            raw_chunks = [("Narrador", clean)]

        chunk_dicts: list[dict] = []
        for spk_name, chunk_txt in raw_chunks:
            prof = _register(spk_name)
            prof["lines"] += 1
            chunk_dicts.append({
                "speaker": spk_name,
                "text": chunk_txt,
                "color": prof["color"],
                "role": prof["role"],
                "voice_id": prof["voice_id"],
                "pitch": prof["pitch"],
                "speed": prof["speed"],
            })

        main_prof = _register(speaker)
        mood_id, mood_label = detect_scene_mood(clean)
        sfx_hits = detect_paragraph_sfx(clean)
        segments.append({
            "index": idx,
            "text": clean,
            "speaker": speaker,
            "color": main_prof["color"],
            "role": main_prof["role"],
            "voice_id": main_prof["voice_id"],
            "pitch": main_prof["pitch"],
            "speed": main_prof["speed"],
            "chunks": chunk_dicts,
            "mood_id": mood_id,
            "mood_label": mood_label,
            "sfx_hits": sfx_hits,
            "is_dialogue": is_dialog,
        })
    return segments, cast


def analyze_chapter_cast(
    paragraphs: list[str],
    narrator_voice_id: str = "",
    narrator_pitch: float = 0.0,
    cast_overrides: dict[str, dict] | None = None,
) -> tuple[list[dict], dict[str, dict]]:
    """Backwards-compatible single-chapter wrapper."""
    return analyze_book_and_chapter_cast(
        [{"paragraphs": paragraphs}], 0, narrator_voice_id, narrator_pitch, cast_overrides
    )
