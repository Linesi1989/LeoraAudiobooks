"""Deep Pre-Listening Book Intelligence Analyzer (Local Ollama Qwen 2.5 + Linguistic Whole-Book Pass).

Understands BEFORE playback starts:
  - Narrative POV (1st-person vs 3rd-person) & whether Protagonist == Narrator (shares same voice!).
  - Full character cast across ALL chapters, filtering false positives & merging aliases (e.g. Poirot = Hércules Poirot).
  - Accurate Gender (M/F) & Age (young/adult/elder) for every character.
  - Intelligent voice allocation using ONLY human neural voices (Supertonic + Kokoro + Cloned; ZERO Piper)
    with natural pitch & speed tiers when a book has many characters.
"""
from __future__ import annotations

from collections import Counter
import json
import re
import urllib.request

from .neural_bridge import list_neural_voices

OLLAMA_URL = "http://127.0.0.1:11434"
PREFERRED_MODELS = ("qwen2.5:7b-instruct", "qwen2.5:7b", "qwen2.5:3b", "llama3.2", "phi3.5", "nemotron-3.5-bolt:e4b")

_STOP_NAMES = {
    "aquel", "aquella", "este", "esta", "ese", "esa", "pero", "cuando", "entonces", "mientras",
    "donde", "como", "porque", "aunque", "luego", "después", "antes", "ahora", "siempre", "nunca",
    "solo", "sólo", "todo", "toda", "todos", "nada", "nadie", "alguien", "quien", "quién", "cual",
    "uno", "una", "dos", "tres", "sin", "con", "para", "por", "sobre", "entre", "desde", "hasta",
    "capítulo", "capitulo", "parte", "libro", "prólogo", "prologo", "epílogo", "epilogo", "señor",
    "señora", "señorita", "don", "doña", "dios", "cielo", "tierra", "noche", "día", "mañana",
    "tarde", "casa", "ciudad", "mundo", "vida", "muerte", "tiempo", "historia", "tiempo", "voz",
    "también", "tampoco", "quizá", "quizás", "aquí", "allí", "ahí", "así", "bien", "mal", "muy",
    "más", "menos", "poco", "mucho", "otro", "otra", "otros", "mismo", "misma", "bueno", "buena",
    "sí", "no", "oh", "ah", "ay", "pues", "claro", "cierto", "verdad", "gracias", "hola", "adiós",
    "joven", "viejo", "hombre", "mujer", "niño", "niña", "chico", "chica", "voz", "ella", "él",
    "qué", "que", "eso", "esto", "aquello", "cuál", "cual", "cómo", "dónde", "cuándo", "porqué", "quiénes",
}

_VERBS = (
    r"dijo|pregunt[óo]|respondi[óo]|susurr[óo]|exclam[óo]|explic[óo]|murmur[óo]|grit[óo]|"
    r"a[ñn]adi[óo]|contest[óo]|dec[íi]a|replic[óo]|interrumpi[óo]|musit[óo]|orden[óo]|coment[óo]|insisti[óo]"
)
_ATTR_RE = re.compile(
    rf"\b(?:{_VERBS})\s+(?:(?:el|la|un|una|su|mi)\s+)?"
    r"((?:(?:don|do[ñn]a|señor|señora|señorita|monsieur|madame|mademoiselle|coronel|doctor|doctora|capit[áa]n|maestro|maestra|princesa|conde|condesa|padre|madre|abuelo|abuela)\s+)?"
    r"[A-ZÁÉÍÓÚÑ][a-záéíóúñ]{2,18}(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]{2,18})?)",
    re.UNICODE,
)
_PRE_ATTR_RE = re.compile(rf"([A-ZÁÉÍÓÚÑ][a-záéíóúñ]{{2,18}})\s+(?:{_VERBS})\b", re.UNICODE)

_FEM_TITLES = ("señora", "señorita", "doña", "madame", "mademoiselle", "princesa", "condesa", "doctora", "maestra", "madre", "abuela", "reina", "dama", "hermana", "tía", "sor", "miss", "mrs")
_MALE_TITLES = ("señor", "don", "monsieur", "coronel", "doctor", "capitán", "maestro", "conde", "padre", "abuelo", "rey", "príncipe", "detective", "inspector", "profesor", "mr")
_ELDER_HINTS = ("abuelo", "abuela", "anciano", "anciana", "viejo", "vieja", "maestro", "coronel", "princesa", "don ", "doña ", "monsieur", "madame", "doctor", "profesor", "poirot")
_YOUNG_HINTS = ("niño", "niña", "joven", "chico", "chica", "aprendiz", "muchacho", "muchacha", "hijo", "hija")
_FEM_NAMES = {"elena", "sofía", "sofia", "maría", "maria", "mary", "ana", "clara", "laura", "isabel", "carmen", "lucía", "lucia", "valeria", "camila", "greta", "hildegarde", "berenice", "natasha", "olga", "sonia", "julia", "rosa", "marta", "teresa", "beatriz", "alicia", "sara", "paula", "andrea", "carolina", "victoria", "eva", "diana", "helena"}

_FIRST_PERSON_RE = re.compile(r"\b(yo|me|mi|mis|conmigo|vi|sentí|pensé|dije|caminé|estaba yo|recuerdo|había visto|no pude|me acerqué|mi madre|mi padre)\b", re.IGNORECASE)
_FEM_SELF_RE = re.compile(r"\b(estaba cansada|me sentí sola|soy una mujer|era una niña|me quedé quieta|estaba segura|yo misma)\b", re.IGNORECASE)
_MALE_SELF_RE = re.compile(r"\b(estaba cansado|me sentí solo|soy un hombre|era un niño|me quedé quieto|estaba seguro|yo mismo)\b", re.IGNORECASE)

# Natural pitch tiers (in semitones) when a book has more characters than available voices in a gender pool
_PITCH_TIERS = (0.0, -1.4, +1.2, -2.2, +1.9, -0.7, +0.6)
_SPEAKER_COLORS = ("#38BDF8", "#F472B6", "#34D399", "#A78BFA", "#FB923C", "#FACC15", "#2DD4BF", "#F87171", "#818CF8", "#FB7185")


def _detect_pov_heuristic(all_paras: list[str]) -> tuple[str, str]:
    """Return (pov: 'first_person'|'third_person', narrator_gender: 'M'|'F')."""
    non_dlg = [p for p in all_paras[:160] if p and not p.lstrip().startswith(("—", "–", "-", "«", '"'))]
    sample = " ".join(non_dlg[:80])
    words = max(1, len(sample.split()))
    fp_hits = len(_FIRST_PERSON_RE.findall(sample))
    pov = "first_person" if (fp_hits / words) >= 0.028 and fp_hits >= 10 else "third_person"
    fem_self = len(_FEM_SELF_RE.findall(sample))
    male_self = len(_MALE_SELF_RE.findall(sample))
    gender = "F" if fem_self > male_self else "M"
    return pov, gender


def _extract_candidates_heuristic(all_paras: list[str]) -> tuple[list[dict], list[str]]:
    """Scan ALL chapters for real speaking characters, gender clues, and representative dialogue excerpts."""
    counts: Counter[str] = Counter()
    ctx_snippets: dict[str, list[str]] = {}
    sample_dialogues: list[str] = []

    for para in all_paras:
        p = str(para or "").strip()
        if not p:
            continue
        if p.startswith(("—", "–", "«", '"')) and len(sample_dialogues) < 28:
            sample_dialogues.append(p[:180])
        for rx in (_ATTR_RE, _PRE_ATTR_RE):
            for m in rx.finditer(p):
                raw = " ".join(m.group(1).strip().split()).strip(" ,.;:!?")
                toks = [t for t in raw.split() if t.lower() not in _STOP_NAMES]
                if not toks:
                    continue
                cand = " ".join(toks[:2])
                if cand.lower() in _STOP_NAMES or len(cand) < 3:
                    continue
                counts[cand] += 1
                if len(ctx_snippets.setdefault(cand, [])) < 3:
                    ctx_snippets[cand].append(p[:160])

    # Merge simple single-token aliases into longer canonical names (e.g. 'Poirot' -> 'Hércules Poirot')
    top_names = [n for n, _ in counts.most_common(40)]
    canonical_map: dict[str, str] = {}
    multi_names = [n for n in top_names if " " in n]
    for n in top_names:
        if " " not in n:
            parent = next((mn for mn in multi_names if n.lower() in mn.lower().split()), "")
            canonical_map[n] = parent or n
        else:
            canonical_map[n] = n

    merged_counts: Counter[str] = Counter()
    merged_aliases: dict[str, set[str]] = {}
    merged_ctx: dict[str, str] = {}
    for n, c in counts.items():
        if n not in canonical_map:
            continue
        canon = canonical_map[n]
        merged_counts[canon] += c
        merged_aliases.setdefault(canon, set()).add(n)
        merged_ctx[canon] = (merged_ctx.get(canon, "") + " " + " ".join(ctx_snippets.get(n, []))).strip()

    chars = []
    for canon, cnt in merged_counts.most_common(26):
        low = canon.lower()
        ctx_low = merged_ctx.get(canon, "").lower()
        fem_score = sum(2 for t in _FEM_TITLES if t in low or f"{t} {low}" in ctx_low)
        male_score = sum(2 for t in _MALE_TITLES if t in low or f"{t} {low}" in ctx_low)
        first_tok = low.split()[0]
        if first_tok in _FEM_NAMES or (first_tok.endswith("a") and first_tok not in ("luca", "borja", "garcía", "nicola")):
            fem_score += 2
        if re.search(rf"\b(ella|la\s+{re.escape(first_tok)}|señora\s+{re.escape(first_tok)}|señorita\s+{re.escape(first_tok)})\b", ctx_low):
            fem_score += 2
        if re.search(rf"\b(él|el\s+{re.escape(first_tok)}|señor\s+{re.escape(first_tok)}|don\s+{re.escape(first_tok)})\b", ctx_low):
            male_score += 2
        gender = "F" if fem_score > male_score else "M"
        age = "elder" if any(h in low or h in ctx_low for h in _ELDER_HINTS) else ("young" if any(h in low for h in _YOUNG_HINTS) else "adult")
        chars.append({
            "name": canon,
            "aliases": sorted(merged_aliases.get(canon, {canon})),
            "gender": gender,
            "age": age,
            "mentions": cnt,
            "role_desc": "",
        })
    return chars, sample_dialogues


def _pick_ollama_model() -> str:
    try:
        with urllib.request.urlopen(f"{OLLAMA_URL}/api/tags", timeout=2) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        avail = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
        for pref in PREFERRED_MODELS:
            for a in avail:
                if a == pref or a.startswith(pref.split(":")[0]):
                    return a
        return avail[0] if avail else ""
    except Exception:
        return ""


def _enrich_with_ollama(
    title: str, author: str, opening_excerpt: str, dialogues: list[str], candidates: list[dict]
) -> dict | None:
    model = _pick_ollama_model()
    if not model:
        return None
    cand_names = [c["name"] for c in candidates[:22]]
    prompt = (
        f'Analiza el libro "{title}" ({author}) para asignar voces de audiolibro dramatizado.\n'
        f"INICIO DEL LIBRO:\n{opening_excerpt[:1500]}\n\n"
        f"MUESTRA DE DIÁLOGOS:\n" + "\n".join(dialogues[:14]) + "\n\n"
        f"NOMBRES CANDIDATOS DETECTADOS: {json.dumps(cand_names, ensure_ascii=False)}\n\n"
        "Responde ÚNICAMENTE un JSON válido (sin markdown ni texto extra) con este formato exacto:\n"
        '{"pov":"first_person"|"third_person","narrator_is_protagonist":true|false,'
        '"narrator_gender":"M"|"F","protagonist_name":"Nombre o vacío",'
        '"summary_note":"Resumen breve de 1 línea en español",'
        '"characters":[{"name":"Nombre Canónico","aliases":["Alias1","Alias2"],"gender":"M"|"F","age":"young"|"adult"|"elder","role_desc":"Rol corto"}]}\n'
        "Reglas: fusiona alias del mismo personaje (ej. Poirot y Hércules Poirot), elimina palabras que NO sean personajes reales, clasifica con precisión M/F y edad."
    )
    body = json.dumps({
        "model": model,
        "prompt": prompt,
        "format": "json",
        "stream": False,
        "options": {"temperature": 0.1, "num_predict": 900},
    }).encode("utf-8")
    try:
        req = urllib.request.Request(f"{OLLAMA_URL}/api/generate", data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=42) as resp:
            out = json.loads(resp.read().decode("utf-8", errors="ignore"))
        parsed = json.loads(str(out.get("response") or "").strip())
        if isinstance(parsed, dict) and isinstance(parsed.get("characters"), list):
            parsed["_model"] = model
            return parsed
    except Exception:
        pass
    return None


def analyze_full_book(book: dict, narrator_voice_id: str = "", progress_cb=None) -> dict:
    """Run deep pre-listening analysis on the entire book and produce complete voice + pitch assignments."""
    def _prog(pct: int, msg: str) -> None:
        if progress_cb:
            progress_cb(pct, msg)

    chapters = book.get("chapters", [])
    all_paras = [p for ch in chapters for p in ch.get("paragraphs", []) if str(p or "").strip()]
    _prog(15, f"Leyendo {len(chapters)} capítulos ({len(all_paras):,} párrafos) y perspectiva narrativa…")

    pov, narr_gender = _detect_pov_heuristic(all_paras)
    candidates, dialogues = _extract_candidates_heuristic(all_paras)
    opening_excerpt = "\n".join(all_paras[:18])

    _prog(45, "Analizando personajes, género (♂/♀), alias y narrador con IA local…")
    ai = _enrich_with_ollama(book.get("title", ""), book.get("author", ""), opening_excerpt, dialogues, candidates)

    protagonist_name = ""
    narrator_is_protagonist = pov == "first_person"
    summary_note = ""
    ai_model = "Analizador Lingüístico Local"
    final_chars = list(candidates)

    if ai:
        ai_model = f"IA Local ({ai.get('_model', 'Ollama')})"
        pov = "first_person" if ai.get("pov") == "first_person" else "third_person"
        narrator_is_protagonist = bool(ai.get("narrator_is_protagonist")) or (pov == "first_person")
        if ai.get("narrator_gender") in ("M", "F"):
            narr_gender = ai["narrator_gender"]
        protagonist_name = str(ai.get("protagonist_name") or "").strip()
        summary_note = str(ai.get("summary_note") or "").strip()

        ai_list = []
        seen_names: set[str] = set()
        for c in ai.get("characters", []):
            name = str(c.get("name") or "").strip()
            if not name or name.lower() in _STOP_NAMES or name.lower() in seen_names:
                continue
            seen_names.add(name.lower())
            aliases = [str(a).strip() for a in (c.get("aliases") or []) if str(a).strip()]
            if name not in aliases:
                aliases.insert(0, name)
            ai_list.append({
                "name": name,
                "aliases": aliases,
                "gender": "F" if str(c.get("gender") or "").upper() == "F" else "M",
                "age": c.get("age") if c.get("age") in ("young", "adult", "elder") else "adult",
                "role_desc": str(c.get("role_desc") or "").strip()[:48],
            })
        # Append any high-frequency heuristic characters AI might have omitted
        for hc in candidates:
            low = hc["name"].lower()
            already = any(low == ac["name"].lower() or any(low == a.lower() for a in ac["aliases"]) for ac in ai_list)
            if not already and hc.get("mentions", 0) >= 2:
                ai_list.append(hc)
        if ai_list:
            final_chars = ai_list

    _prog(80, f"Asignando voces neuronales humanas y variaciones de tono a {len(final_chars)} personajes…")

    voices = list_neural_voices()
    male_pool = [v["id"] for v in voices if (v.get("gender") or "M").upper() == "M"] or ["supertonic:M1"]
    fem_pool = [v["id"] for v in voices if (v.get("gender") or "F").upper() == "F"] or ["supertonic:F1"]

    narr_default = narrator_voice_id if (narrator_voice_id and any(v["id"] == narrator_voice_id for v in voices)) else (
        fem_pool[0] if narr_gender == "F" else male_pool[0]
    )

    # Remove narrator voice from regular character pool so Narrador stays distinct (unless 1st-person protagonist!)
    m_chars = [v for v in male_pool if v != narr_default] or male_pool
    f_chars = [v for v in fem_pool if v != narr_default] or fem_pool

    cast_profiles: dict[str, dict] = {
        "Narrador": {
            "name": "Narrador" if not (narrator_is_protagonist and protagonist_name) else f"Narrador ({protagonist_name})",
            "canonical": "Narrador",
            "color": _SPEAKER_COLORS[0],
            "gender": narr_gender,
            "role": "narrator",
            "age": "adult",
            "role_desc": "Protagonista y Narrador (1ª persona)" if narrator_is_protagonist else "Narrador principal (3ª persona)",
            "voice_id": narr_default,
            "pitch": 0.0,
            "speed": 1.0,
            "aliases": ["Narrador"],
            "is_narrator_self": narrator_is_protagonist,
        }
    }
    alias_map: dict[str, str] = {"narrador": "Narrador"}

    m_idx = 0
    f_idx = 0
    for i, ch in enumerate(final_chars):
        cname = ch["name"]
        gender = ch.get("gender", "M")
        age = ch.get("age", "adult")
        aliases = list(dict.fromkeys([cname, *(ch.get("aliases") or [])]))

        # Link 1st-person Protagonist directly to Narrador voice!
        is_protag = bool(
            narrator_is_protagonist
            and protagonist_name
            and (
                cname.lower() == protagonist_name.lower()
                or protagonist_name.lower() in cname.lower()
                or any(a.lower() == protagonist_name.lower() for a in aliases)
            )
        )
        if is_protag:
            for a in aliases:
                alias_map[a.lower()] = "Narrador"
            cast_profiles["Narrador"]["aliases"] = sorted(set(cast_profiles["Narrador"]["aliases"] + aliases))
            continue

        if gender == "F":
            vid = f_chars[f_idx % len(f_chars)]
            tier = f_idx // len(f_chars)
            f_idx += 1
        else:
            vid = m_chars[m_idx % len(m_chars)]
            tier = m_idx // len(m_chars)
            m_idx += 1

        # Apply natural pitch tier when there are more characters than base human voices, plus age nuance
        base_pitch = _PITCH_TIERS[tier % len(_PITCH_TIERS)]
        age_pitch = -1.1 if age == "elder" else (0.9 if age == "young" else 0.0)
        pitch = round(max(-3.2, min(3.0, base_pitch + age_pitch)), 1)
        speed = 0.93 if age == "elder" else (1.05 if age == "young" else (1.02 if gender == "F" else 0.99))

        cast_profiles[cname] = {
            "name": cname,
            "canonical": cname,
            "color": _SPEAKER_COLORS[(i + 1) % len(_SPEAKER_COLORS)],
            "gender": gender,
            "role": "female" if gender == "F" else ("elder" if age == "elder" else "male"),
            "age": age,
            "role_desc": ch.get("role_desc", ""),
            "voice_id": vid,
            "pitch": pitch,
            "speed": speed,
            "aliases": aliases,
            "is_narrator_self": False,
        }
        for a in aliases:
            alias_map[a.lower()] = cname

    males = sum(1 for k, v in cast_profiles.items() if k != "Narrador" and v["gender"] == "M")
    fems = sum(1 for k, v in cast_profiles.items() if k != "Narrador" and v["gender"] == "F")
    pov_txt = (
        f"1ª Persona (Narrador = {protagonist_name or 'Protagonista'} · {'♀' if narr_gender == 'F' else '♂'})"
        if narrator_is_protagonist
        else "3ª Persona"
    )
    if not summary_note:
        summary_note = f"{pov_txt} · {len(cast_profiles) - 1} personajes ({males}♂ / {fems}♀)"

    _prog(100, f"✓ Análisis completo: {summary_note}")
    return {
        "pov": pov,
        "narrator_is_protagonist": narrator_is_protagonist,
        "narrator_gender": narr_gender,
        "protagonist_name": protagonist_name,
        "summary_note": summary_note,
        "ai_model": ai_model,
        "cast_profiles": cast_profiles,
        "alias_map": alias_map,
    }
