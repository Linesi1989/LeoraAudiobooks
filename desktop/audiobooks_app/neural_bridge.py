"""Shared Aitana Neural TTS Bridge for LeoraAudiobooks & Leora Historias (Human Voices Only: Cloned + Supertonic + Kokoro).

Guarantees:
  1. Always prioritizes ~/Aitana/src over /opt/leoos/jarvis/src.
  2. Excludes robotic Piper and espeak-ng/spd-say from studio audiobook narration.
  3. Registers atexit cleanup so NO audio or worker process can survive window close.
"""
from __future__ import annotations

import atexit
from pathlib import Path
import shutil
import subprocess
import sys
import threading

_AITANA_SRC = Path.home() / "Aitana/src"
_OPT_SRC = Path("/opt/leoos/jarvis/src")
_BRIDGE_LOCK = threading.Lock()
_CLEANUP_REGISTERED = False


def ensure_aitana_path() -> None:
    target = str(_AITANA_SRC) if _AITANA_SRC.is_dir() else str(_OPT_SRC)
    if target in sys.path:
        sys.path.remove(target)
    sys.path.insert(0, target)


def list_neural_voices() -> list[dict]:
    """Return ONLY natural human neural voices: Custom Cloned + Supertonic (10) + Kokoro-82M (7). ZERO Piper."""
    ensure_aitana_path()
    voices: list[dict] = []
    seen: set[str] = set()
    try:
        import voice_profiles as vp
        for v in vp.list_available_voices():
            if v.get("engine") == "piper" and not v.get("custom"):
                continue
            vid = str(v.get("id") or "")
            if vid and vid not in seen:
                seen.add(vid)
                voices.append(dict(v))
        if vp.kokoro_available():
            for v in vp.BUILTIN_KOKORO_VOICES:
                if v["id"] not in seen:
                    seen.add(v["id"])
                    voices.append(dict(v))
    except Exception:
        pass
    return voices


def resolve_neural_spec(voice_id: str | None, speed: float = 1.0, pitch: float = 0.0) -> dict:
    """Resolve any Custom Cloned, Supertonic or Kokoro voice id into a runnable neural spec."""
    ensure_aitana_path()
    import voice_profiles as vp
    spec = vp.resolve_voice_spec(voice_id or None)
    if voice_id and spec.get("id") != voice_id:
        for cand in (vp.BUILTIN_SUPERTONIC_VOICES + vp.BUILTIN_KOKORO_VOICES):
            if cand["id"] == voice_id:
                spec = dict(cand)
                break
    spec["speed"] = round(max(0.75, min(1.55, float(speed))), 2)
    spec["pitch"] = round(max(-6.0, min(6.0, float(pitch))), 1)
    return spec


def speak_neural(text: str, voice_id: str, speed: float, pitch: float, cancel_ev: threading.Event) -> None:
    """Speak text using Aitana's local Supertonic/Kokoro human neural engine (NEVER robotic Piper/espeak)."""
    clean = " ".join(str(text or "").strip().split())
    if not clean or cancel_ev.is_set():
        return
    _register_exit_hook()
    ensure_aitana_path()
    import neural

    spec = resolve_neural_spec(voice_id, speed=speed, pitch=pitch)
    try:
        neural.speak(clean, cancel=cancel_ev.is_set, voice_override=spec)
        return
    except neural.Stopped:
        return
    except Exception as exc:
        if cancel_ev.is_set():
            return
        print(f"[neural_bridge] primary voice '{voice_id}' failed ({exc}), falling back to supertonic:M1", file=sys.stderr)
        try:
            fb_spec = resolve_neural_spec("supertonic:M1", speed=speed, pitch=pitch)
            neural.speak(clean, cancel=cancel_ev.is_set, voice_override=fb_spec)
        except Exception as exc2:
            if not cancel_ev.is_set():
                print(f"[neural_bridge] fallback failed: {exc2}", file=sys.stderr)


def shutdown_neural_audio() -> None:
    """Hard-stop Aitana neural TTS worker + paplay + any residual speech-dispatcher queue."""
    with _BRIDGE_LOCK:
        try:
            ensure_aitana_path()
            import neural
            neural.shutdown()
        except Exception:
            pass
        spd = shutil.which("spd-say")
        if spd:
            try:
                subprocess.run([spd, "-C"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=0.8, check=False)
            except Exception:
                pass


def _register_exit_hook() -> None:
    global _CLEANUP_REGISTERED
    if _CLEANUP_REGISTERED:
        return
    _CLEANUP_REGISTERED = True
    atexit.register(shutdown_neural_audio)
