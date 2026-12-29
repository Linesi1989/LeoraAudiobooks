"""Persistent library, reading progress, cast overrides and audio studio settings for LeoraAudiobooks."""
from __future__ import annotations

import json
from pathlib import Path

from .parser import build_showcase_book

DATA_DIR = Path.home() / ".local/share/leoos/audiobooks"
STATE_FILE = DATA_DIR / "library.json"

DEFAULT_STATE = {
    "paper_theme": "night",
    "speed": 1.0,
    "pitch": 0.0,
    "font_size": 16,
    "narrator_voice_id": "",
    "ambience_on": True,
    "ambience_vol": 26,
    "manual_bg_id": "auto",
    "sfx_on": True,
    "sfx_vol": 58,
    "progress": {},
    "bookmarks": {},
    "cast_overrides": {},
    "book_analyses": {},
    "books": [],
}


def load_store() -> dict:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    data = {k: (dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v) for k, v in DEFAULT_STATE.items()}
    if STATE_FILE.is_file():
        try:
            loaded = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data.update(loaded)
        except Exception:
            pass
    if not data.get("books"):
        data["books"] = [build_showcase_book()]
    return data


def save_store(data: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(STATE_FILE)
