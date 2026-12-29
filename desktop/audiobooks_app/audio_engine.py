"""Multi-Voice Neural TTS + 28 Ambiences + 16 Spaces + 40 Foley SFX Mixer for LeoraAudiobooks."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading

from PyQt5.QtCore import QObject, pyqtSignal

from .neural_bridge import shutdown_neural_audio, speak_neural
from .sound_catalog import SFX_DIR, SFX_LABELS, resolve_bg_track


class AudiobookAudioEngine(QObject):
    """Plays multi-voice dramatized chapters with live background music/spaces and automatic/live Foley SFX."""

    segment_started = pyqtSignal(int)
    sfx_triggered = pyqtSignal(str)
    bg_changed = pyqtSignal(str)
    playback_finished = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._stop_ev = threading.Event()
        self._worker: threading.Thread | None = None
        self._amb_proc: subprocess.Popen | None = None
        self._tts_proc: subprocess.Popen | None = None
        self._sfx_procs: list[subprocess.Popen] = []
        self._cur_bg: str = ""
        self._lock = threading.Lock()

        self.speed: float = 1.0
        self.pitch_offset: float = 0.0
        self.ambience_on: bool = True
        self.ambience_vol: int = 24
        self.manual_bg_id: str = "auto"  # "auto" | ambience id | "space:<id>"
        self.sfx_on: bool = True
        self.sfx_vol: int = 58
        self.is_playing: bool = False

    def start_sequence(self, segments: list[dict], start_index: int = 0) -> None:
        self.stop()
        if not segments or start_index >= len(segments):
            return
        self._stop_ev = threading.Event()
        self.is_playing = True
        stop_ev = self._stop_ev

        def _run():
            try:
                for idx in range(start_index, len(segments)):
                    if stop_ev.is_set():
                        break
                    seg = segments[idx]
                    self.segment_started.emit(idx)

                    target_bg = seg.get("mood_id", "calm") if self.manual_bg_id == "auto" else self.manual_bg_id
                    if self.ambience_on:
                        self.ensure_background(target_bg)
                    else:
                        self.stop_background()

                    if self.sfx_on:
                        sfx_hits = seg.get("sfx_hits") or []
                        if sfx_hits:
                            sid, slbl = sfx_hits[0]
                            self.play_sfx(sid)
                            self.sfx_triggered.emit(slbl)
                        else:
                            self.sfx_triggered.emit("SFX: Listo")

                    chunks = seg.get("chunks") or [seg]
                    for ch in chunks:
                        if stop_ev.is_set():
                            break
                        rate = max(0.70, min(1.80, float(self.speed) * float(ch.get("speed") or 1.0)))
                        pitch = max(-6.0, min(6.0, float(ch.get("pitch") or 0.0) + float(self.pitch_offset)))
                        self._speak_blocking(
                            str(ch.get("text") or ""),
                            voice_id=str(ch.get("voice_id") or ""),
                            speed=rate,
                            pitch=pitch,
                            stop_ev=stop_ev,
                            role=str(ch.get("role") or "narrator"),
                        )
            finally:
                self.stop_background()
                self.is_playing = False
                if not stop_ev.is_set():
                    self.playback_finished.emit()

        self._worker = threading.Thread(target=_run, daemon=True)
        self._worker.start()

    def preview_voice(self, voice_id: str, sample_text: str, pitch: float = 0.0, speed: float = 1.0) -> None:
        """Speak a short voice preview asynchronously without blocking the UI."""
        ev = threading.Event()
        threading.Thread(
            target=self._speak_blocking,
            args=(sample_text, voice_id, speed, pitch, ev, "narrator"),
            daemon=True,
        ).start()

    def stop(self, shutdown_worker: bool = False) -> None:
        self._stop_ev.set()
        self.is_playing = False
        with self._lock:
            if self._tts_proc is not None and self._tts_proc.poll() is None:
                try:
                    self._tts_proc.terminate()
                except Exception:
                    pass
            self._tts_proc = None
            for p in self._sfx_procs:
                if p.poll() is None:
                    try:
                        p.terminate()
                    except Exception:
                        pass
            self._sfx_procs.clear()
        self.stop_background()
        if shutdown_worker:
            shutdown_neural_audio()

    def set_background_mode(self, track_id: str, play_now: bool = False) -> None:
        self.manual_bg_id = track_id or "auto"
        if not self.ambience_on:
            self.stop_background()
            return
        if self.manual_bg_id != "auto" and (play_now or self.is_playing):
            self.ensure_background(self.manual_bg_id, force=True)

    def ensure_background(self, track_id: str, force: bool = False) -> None:
        mp3, label = resolve_bg_track(track_id)
        if mp3 is None:
            return
        key = f"{track_id}:{self.ambience_vol}"
        if not force and key == self._cur_bg and self._amb_proc is not None and self._amb_proc.poll() is None:
            return
        self.stop_background()
        ffplay = shutil.which("ffplay")
        if not ffplay:
            return
        env = os.environ.copy()
        env.setdefault("SDL_AUDIODRIVER", "pulseaudio")
        try:
            with self._lock:
                self._cur_bg = key
                self._amb_proc = subprocess.Popen(
                    [ffplay, "-nodisp", "-loglevel", "quiet", "-loop", "0", "-volume", str(int(self.ambience_vol)), str(mp3)],
                    env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
            self.bg_changed.emit(label)
        except Exception:
            pass

    def stop_background(self) -> None:
        with self._lock:
            self._cur_bg = ""
            if self._amb_proc is not None and self._amb_proc.poll() is None:
                try:
                    self._amb_proc.terminate()
                except Exception:
                    pass
            self._amb_proc = None

    def play_sfx(self, sfx_id: str) -> bool:
        """Fire one of the 40 real Foley SFX MP3s immediately (one-shot overlay)."""
        mp3 = SFX_DIR / f"{sfx_id}.mp3"
        ffplay = shutil.which("ffplay")
        if not (mp3.is_file() and ffplay):
            return False
        env = os.environ.copy()
        env.setdefault("SDL_AUDIODRIVER", "pulseaudio")
        try:
            proc = subprocess.Popen(
                [ffplay, "-nodisp", "-autoexit", "-loglevel", "quiet", "-volume", str(int(self.sfx_vol)), str(mp3)],
                env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            with self._lock:
                self._sfx_procs = [p for p in self._sfx_procs if p.poll() is None]
                self._sfx_procs.append(proc)
            self.sfx_triggered.emit(SFX_LABELS.get(sfx_id, f"SFX · {sfx_id}"))
            return True
        except Exception:
            return False

    def _speak_blocking(
        self, text: str, voice_id: str, speed: float, pitch: float, stop_ev: threading.Event, role: str
    ) -> None:
        speak_neural(text, voice_id=voice_id, speed=speed, pitch=pitch, cancel_ev=stop_ev)
