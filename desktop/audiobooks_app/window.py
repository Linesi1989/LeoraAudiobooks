"""Main Liquid Glass Window Controller for LeoraAudiobooks (Full Voces del Libro Studio)."""
from __future__ import annotations

import html
import sys

from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QApplication, QFileDialog, QListWidgetItem, QWidget

from macos_ui import enable_mac_frameless, read_appearance_full, sf_icon
from .audio_engine import AudiobookAudioEngine
from .cast_engine import analyze_book_and_chapter_cast, list_studio_voices
from .dialogs import BookAnalysisDialog, CastStudioDialog, SoundGalleryDialog, VoiceCloneDialog
from .drive_library import DriveCatalogDialog
from .parser import parse_book_file
from .storage import load_store, save_store
from .theme import apply_audiobooks_theme
from .ui_builder import build_audiobooks_ui, refresh_audiobooks_sf_icons


class LeoraAudiobooksWindow(QWidget):
    """Native LeoraOS 1 Flowers Gate Dramatic Audiobook Studio."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Leora Audiobooks · LeoraOS")
        self.setMinimumSize(920, 560)
        enable_mac_frameless(self)

        self.store = load_store()
        self.voices = list_studio_voices()
        self.audio = AudiobookAudioEngine(self)
        self.audio.speed = float(self.store.get("speed", 1.0))
        self.audio.pitch_offset = float(self.store.get("pitch", 0.0))
        self.audio.ambience_on = bool(self.store.get("ambience_on", True))
        self.audio.ambience_vol = int(self.store.get("ambience_vol", 26))
        self.audio.manual_bg_id = str(self.store.get("manual_bg_id", "auto"))
        self.audio.sfx_on = bool(self.store.get("sfx_on", True))
        self.audio.sfx_vol = int(self.store.get("sfx_vol", 58))

        self.audio.segment_started.connect(self._on_segment_started)
        self.audio.sfx_triggered.connect(lambda txt: self.sfx_badge.setText(txt))
        self.audio.bg_changed.connect(lambda txt: self.mood_lbl.setText(txt))
        self.audio.playback_finished.connect(self._on_chapter_finished)

        self.cur_book_idx = 0
        self.cur_chap_idx = 0
        self.cur_seg_idx = 0
        self.cur_segments: list[dict] = []
        self.cur_cast: dict[str, dict] = {}
        self.view_mode = "teleprompter"
        self.paper_theme = str(self.store.get("paper_theme", "night"))
        self.font_size = int(self.store.get("font_size", 16))
        self._page_colors = {"page_bg": "#0B0D14", "page_fg": "#F4F6FA", "page_hi": "rgba(245,158,11,0.24)"}

        self._sleep_timer = QTimer(self)
        self._sleep_timer.setSingleShot(True)
        self._sleep_timer.timeout.connect(self._on_sleep_stop)

        build_audiobooks_ui(self)
        self._fit_to_screen()
        self._refresh_theme()
        self._populate_books()
        self._select_book(0)

        self._theme_timer = QTimer(self)
        self._theme_timer.setInterval(1800)
        self._theme_timer.timeout.connect(self._refresh_theme)
        self._theme_timer.start()

    def _populate_voice_combo(self) -> None:
        self.voice_combo.blockSignals(True)
        self.voice_combo.clear()
        self.voices = list_studio_voices()
        for v in self.voices:
            tag = "★" if v.get("custom") else ("♀" if v.get("gender") == "F" else "♂")
            self.voice_combo.addItem(f"{tag} {v.get('label', v['id'])}", v["id"])
        saved_vid = str(self.store.get("narrator_voice_id") or "")
        idx = self.voice_combo.findData(saved_vid)
        if idx >= 0:
            self.voice_combo.setCurrentIndex(idx)
        self.voice_combo.blockSignals(False)

    def _fit_to_screen(self) -> None:
        scr = QApplication.primaryScreen()
        if scr is None:
            self.resize(1160, 680)
            return
        avail = scr.availableGeometry()
        w = min(1180, max(920, avail.width() - 48))
        h = min(690, max(560, avail.height() - 44))
        self.resize(w, h)
        self.move(avail.x() + max(0, (avail.width() - w) // 2), avail.y() + max(0, (avail.height() - h) // 2))

    def _toggle_max(self) -> None:
        self.showNormal() if self.isMaximized() else self.showMaximized()
        self._refresh_theme()

    def _refresh_theme(self) -> None:
        self._page_colors = apply_audiobooks_theme(self, self.paper_theme)
        dark = bool(read_appearance_full()[0])
        refresh_audiobooks_sf_icons(self, dark)
        self._render_reader()

    def _populate_books(self) -> None:
        self.book_list.blockSignals(True)
        self.book_list.clear()
        for b in self.store["books"]:
            self.book_list.addItem(QListWidgetItem(b.get("title", "Libro")))
        self.book_list.blockSignals(False)

    def _select_book(self, idx: int) -> None:
        books = self.store["books"]
        if not (0 <= idx < len(books)):
            return
        self.audio.stop()
        self.btn_play.setText(" Escuchar")
        self.btn_play.setIcon(sf_icon("play", size=14, color="#FFFFFF"))
        self.cur_book_idx = idx
        self.book_list.setCurrentRow(idx)
        book = books[idx]
        self.title_lbl.setText(book["title"])
        self.title_lbl.setToolTip(f"{book['title']} · {book.get('author', '')}")

        self.chap_list.blockSignals(True)
        self.chap_list.clear()
        for ch in book.get("chapters", []):
            self.chap_list.addItem(QListWidgetItem(ch.get("title", "Capítulo")))
        self.chap_list.blockSignals(False)

        saved = self.store.get("progress", {}).get(book["id"], {})
        ch_idx = min(int(saved.get("chapter", 0)), max(0, len(book.get("chapters", [])) - 1))
        # Ensure deep AI book analysis runs BEFORE listening if not cached yet
        if book["id"] not in self.store.get("book_analyses", {}):
            self._run_book_analysis(book, show_cast_after=False)
        self._select_chapter(ch_idx, start_seg=int(saved.get("segment", 0)))

    def _run_book_analysis(self, book: dict, show_cast_after: bool = False) -> None:
        narr_vid = str(self.voice_combo.currentData() or self.store.get("narrator_voice_id") or "")
        dlg = BookAnalysisDialog(book, narrator_voice_id=narr_vid, parent=self)
        if dlg.exec_() == BookAnalysisDialog.Accepted and dlg.analysis:
            self.store.setdefault("book_analyses", {})[book["id"]] = dlg.analysis
            save_store(self.store)
            if show_cast_after:
                self._rebuild_chapter_segments()
                self._open_cast_dialog()

    def _select_chapter(self, ch_idx: int, start_seg: int = 0) -> None:
        book = self.store["books"][self.cur_book_idx]
        chaps = book.get("chapters", [])
        if not (0 <= ch_idx < len(chaps)):
            return
        self.audio.stop()
        self.btn_play.setText(" Escuchar")
        self.btn_play.setIcon(sf_icon("play", size=14, color="#FFFFFF"))
        self.cur_chap_idx = ch_idx
        self.chap_list.setCurrentRow(ch_idx)
        self._rebuild_chapter_segments(start_seg=start_seg)

    def _rebuild_chapter_segments(self, start_seg: int | None = None) -> None:
        book = self.store["books"][self.cur_book_idx]
        chaps = book.get("chapters", [])
        narr_vid = str(self.voice_combo.currentData() or self.store.get("narrator_voice_id") or "")
        book_ov = self.store.get("cast_overrides", {}).get(book["id"], {})
        book_an = self.store.get("book_analyses", {}).get(book["id"])
        self.cur_segments, self.cur_cast = analyze_book_and_chapter_cast(
            chaps, self.cur_chap_idx, narrator_voice_id=narr_vid, narrator_pitch=self.audio.pitch_offset,
            cast_overrides=book_ov, book_analysis=book_an,
        )
        if start_seg is not None:
            self.cur_seg_idx = min(start_seg, max(0, len(self.cur_segments) - 1))

        self.btn_cast.setText(f" Reparto ({len(self.cur_cast)})")
        v_map = {v["id"]: v.get("label", v["id"]) for v in self.voices}
        self.cast_list.clear()
        for name, info in self.cur_cast.items():
            v_lbl = v_map.get(info.get("voice_id", ""), "Auto").split("·")[0].strip()
            p_st = float(info.get("pitch", 0.0))
            p_tag = f" {p_st:+.1f}st" if abs(p_st) >= 0.3 else ""
            g_tag = "Narr." if info["role"] == "narrator" else ("F" if info.get("gender") == "F" else "M")
            self.cast_list.addItem(QListWidgetItem(f"[{g_tag}] {info.get('name', name)} → {v_lbl}{p_tag}"))
        self._render_reader()

    def _render_reader(self) -> None:
        if not self.cur_segments:
            return
        cur = self.cur_segments[self.cur_seg_idx]
        self.speaker_lbl.setText(f"{cur['speaker']} · {cur['voice_id'].split(':')[-1]}")
        self.speaker_lbl.setStyleSheet(f"font-size: 12px; font-weight: 800; color: {cur['color']};")
        if self.audio.manual_bg_id == "auto":
            self.mood_lbl.setText(cur["mood_label"])

        hi = self._page_colors["page_hi"]
        fs = self.font_size
        if self.view_mode == "scene":
            body = (
                f"<div style='margin-top:80px;text-align:center'>"
                f"<div style='font-size:13px;font-weight:800;color:{cur['color']};letter-spacing:1.2px;margin-bottom:14px'>{html.escape(cur['speaker'].upper())}</div>"
                f"<div style='font-size:{fs + 8}px;line-height:1.55;font-weight:600'>{html.escape(cur['text'])}</div>"
                f"<div style='margin-top:24px;font-size:12px;opacity:0.7'>{html.escape(cur['mood_label'])} · Párrafo {self.cur_seg_idx + 1}/{len(self.cur_segments)}</div></div>"
            )
            self.reader.setHtml(body)
            return

        blocks = []
        for s in self.cur_segments:
            active = s["index"] == self.cur_seg_idx
            sfx_tag = f" <span style='color:#FBBF24;font-size:11px'>[{html.escape(s['sfx_hits'][0][1])}]</span>" if s.get("sfx_hits") else ""
            style = f"background:{hi};border-left:4px solid {s['color']};padding:10px 14px;border-radius:10px;font-weight:600;" if active else "padding:6px 10px;opacity:0.86;"
            if self.view_mode == "teleprompter" and len(s.get("chunks") or []) > 1:
                parts_html = " ".join(
                    f"<span style='color:{c['color']};font-weight:800;font-size:11px'>[{html.escape(c['speaker'])}]</span> {html.escape(c['text'])}"
                    for c in s["chunks"]
                )
                blocks.append(f"<p style='{style};font-size:{fs}px;line-height:1.68;margin:8px 0'>{parts_html}{sfx_tag}</p>")
            else:
                tag = f"<span style='color:{s['color']};font-weight:800;font-size:11px'>[{html.escape(s['speaker'])}]</span> " if (self.view_mode == "teleprompter" and s["is_dialogue"]) else ""
                blocks.append(f"<p style='{style};font-size:{fs}px;line-height:1.68;margin:8px 0'>{tag}{html.escape(s['text'])}{sfx_tag}</p>")
        self.reader.setHtml("".join(blocks))

    def _open_sound_gallery(self) -> None:
        SoundGalleryDialog(self.audio, self._select_bg_from_gallery, self._sync_audio_ui_and_save, self).exec_()

    def _select_bg_from_gallery(self, track_id: str, play_now: bool) -> None:
        idx = self.bg_combo.findData(track_id)
        if idx >= 0:
            self.bg_combo.setCurrentIndex(idx)
        self.audio.set_background_mode(track_id, play_now=play_now)
        self.store["manual_bg_id"] = track_id
        save_store(self.store)

    def _open_cast_dialog(self) -> None:
        book = self.store["books"][self.cur_book_idx]
        book_an = self.store.get("book_analyses", {}).get(book["id"])
        dlg = CastStudioDialog(
            self.cur_cast, self.voices, self.audio, analysis=book_an,
            on_reanalyze=lambda: self._run_book_analysis(book, show_cast_after=True),
            parent=self,
        )
        if dlg.exec_() == CastStudioDialog.Accepted:
            self.store.setdefault("cast_overrides", {})[book["id"]] = dlg.result_overrides()
            save_store(self.store)
            self._rebuild_chapter_segments()

    def _open_clone_dialog(self) -> None:
        if VoiceCloneDialog(self).exec_() == VoiceCloneDialog.Accepted:
            self._populate_voice_combo()
            self._rebuild_chapter_segments()

    def _open_drive_catalog(self) -> None:
        def _on_ready(book: dict) -> None:
            self.store["books"] = [b for b in self.store["books"] if b.get("id") != book.get("id")]
            self.store["books"].insert(0, book)
            save_store(self.store)
            self._populate_books()
            self._select_book(0)
        DriveCatalogDialog(_on_ready, self).exec_()

    def _sync_audio_ui_and_save(self) -> None:
        dark = bool(read_appearance_full()[0])
        fg = "#F8FAFC" if dark else "#111827"
        self.btn_sfx.setText(" SFX")
        self.btn_sfx.setIcon(sf_icon("sound" if self.audio.sfx_on else "volume_mute", size=14, color=fg))
        self.amb_slider.setValue(self.audio.ambience_vol)
        self.sfx_slider.setValue(self.audio.sfx_vol)
        self.store.update({"sfx_on": self.audio.sfx_on, "sfx_vol": self.audio.sfx_vol, "ambience_vol": self.audio.ambience_vol})
        save_store(self.store)

    def _on_book_row(self, row: int) -> None:
        if row >= 0 and row != self.cur_book_idx:
            self._select_book(row)

    def _on_chap_row(self, row: int) -> None:
        if row >= 0 and row != self.cur_chap_idx:
            self._select_chapter(row)

    def _on_view_mode(self) -> None:
        self.view_mode = str(self.view_combo.currentData() or "teleprompter")
        self._render_reader()

    def _on_paper_changed(self) -> None:
        self.paper_theme = str(self.paper_combo.currentData() or "night")
        self.store["paper_theme"] = self.paper_theme
        save_store(self.store)
        self._refresh_theme()

    def _change_font(self, delta: int) -> None:
        self.font_size = max(12, min(28, self.font_size + delta))
        self.store["font_size"] = self.font_size
        save_store(self.store)
        self._render_reader()

    def _save_bookmark(self) -> None:
        book = self.store["books"][self.cur_book_idx]
        self.store.setdefault("bookmarks", {})[book["id"]] = {"chapter": self.cur_chap_idx, "segment": self.cur_seg_idx}
        save_store(self.store)
        self.sfx_badge.setText(f"Marcador · Párrafo {self.cur_seg_idx + 1}")

    def _on_narrator_voice(self) -> None:
        self.store["narrator_voice_id"] = str(self.voice_combo.currentData() or "")
        save_store(self.store)
        self._rebuild_chapter_segments()

    def _on_pitch_changed(self, val: int) -> None:
        self.audio.pitch_offset = round(val / 10.0, 1)
        self.pitch_val_lbl.setText(f"{self.audio.pitch_offset:+.1f}st")
        self.store["pitch"] = self.audio.pitch_offset
        save_store(self.store)

    def _on_speed_changed(self) -> None:
        self.audio.speed = float(self.speed_combo.currentData() or 1.0)
        self.store["speed"] = self.audio.speed
        save_store(self.store)

    def _on_bg_combo(self) -> None:
        tid = str(self.bg_combo.currentData() or "auto")
        self.audio.set_background_mode(tid, play_now=self.audio.is_playing)
        self.store["manual_bg_id"] = tid
        save_store(self.store)

    def _toggle_ambience(self) -> None:
        self.audio.ambience_on = not self.audio.ambience_on
        dark = bool(read_appearance_full()[0])
        fg = "#F8FAFC" if dark else "#111827"
        self.btn_amb.setIcon(sf_icon("music" if self.audio.ambience_on else "volume_mute", size=14, color=fg))
        if not self.audio.ambience_on:
            self.audio.stop_background()
        self.store["ambience_on"] = self.audio.ambience_on
        save_store(self.store)

    def _on_amb_vol(self, val: int) -> None:
        self.audio.ambience_vol = int(val)
        self.store["ambience_vol"] = int(val)

    def _toggle_sfx(self) -> None:
        self.audio.sfx_on = not self.audio.sfx_on
        dark = bool(read_appearance_full()[0])
        fg = "#F8FAFC" if dark else "#111827"
        self.btn_sfx.setIcon(sf_icon("sound" if self.audio.sfx_on else "volume_mute", size=14, color=fg))
        self.store["sfx_on"] = self.audio.sfx_on
        save_store(self.store)

    def _on_sfx_vol(self, val: int) -> None:
        self.audio.sfx_vol = int(val)
        self.store["sfx_vol"] = int(val)

    def _on_sleep_changed(self) -> None:
        mins = int(self.sleep_combo.currentData() or 0)
        self._sleep_timer.stop()
        if mins > 0:
            self._sleep_timer.start(mins * 60 * 1000)

    def _on_sleep_stop(self) -> None:
        self.audio.stop()
        self.btn_play.setText(" Escuchar")
        self.btn_play.setIcon(sf_icon("play", size=14, color="#FFFFFF"))

    def _toggle_play(self) -> None:
        if self.audio.is_playing:
            self.audio.stop()
            self.btn_play.setText(" Continuar")
            self.btn_play.setIcon(sf_icon("play", size=14, color="#FFFFFF"))
        else:
            self.btn_play.setText(" Detener")
            self.btn_play.setIcon(sf_icon("stop", size=14, color="#FFFFFF"))
            self.audio.start_sequence(self.cur_segments, start_index=self.cur_seg_idx)

    def _prev_segment(self) -> None:
        if self.cur_seg_idx > 0:
            self.cur_seg_idx -= 1
            self._render_reader()
            if self.audio.is_playing:
                self.audio.start_sequence(self.cur_segments, start_index=self.cur_seg_idx)

    def _next_segment(self) -> None:
        if self.cur_seg_idx + 1 < len(self.cur_segments):
            self.cur_seg_idx += 1
            self._render_reader()
            if self.audio.is_playing:
                self.audio.start_sequence(self.cur_segments, start_index=self.cur_seg_idx)

    def _on_segment_started(self, idx: int) -> None:
        self.cur_seg_idx = idx
        book = self.store["books"][self.cur_book_idx]
        self.store.setdefault("progress", {})[book["id"]] = {"chapter": self.cur_chap_idx, "segment": idx}
        save_store(self.store)
        self._render_reader()

    def _on_chapter_finished(self) -> None:
        book = self.store["books"][self.cur_book_idx]
        if self.cur_chap_idx + 1 < len(book.get("chapters", [])):
            self._select_chapter(self.cur_chap_idx + 1, start_seg=0)
            self._toggle_play()
        else:
            self.btn_play.setText(" Escuchar")
            self.btn_play.setIcon(sf_icon("play", size=14, color="#FFFFFF"))

    def _import_book(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Abrir libro", "", "Libros (*.pdf *.epub *.txt *.md)")
        if not path:
            return
        book = parse_book_file(path)
        self.store["books"].insert(0, book)
        save_store(self.store)
        self._populate_books()
        self._select_book(0)

    def closeEvent(self, event) -> None:
        self.audio.stop(shutdown_worker=True)
        save_store(self.store)
        super().closeEvent(event)


def run_audiobooks() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Leora Audiobooks")
    app.setApplicationDisplayName("Leora Audiobooks")
    app.setDesktopFileName("org.leoraos.Audiobooks")
    win = LeoraAudiobooksWindow()
    win.show()
    if "--drive" in sys.argv[1:]:
        QTimer.singleShot(260, win._open_drive_catalog)
    elif "--cast" in sys.argv[1:]:
        QTimer.singleShot(260, win._open_cast_dialog)
    elif "--sounds" in sys.argv[1:]:
        QTimer.singleShot(260, win._open_sound_gallery)
    return app.exec_()
