"""Studio Dialogs for LeoraAudiobooks: Sound Gallery (28+16+40 SFX), Cast Studio & Voice Cloner."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QProgressBar, QPushButton, QScrollArea,
    QSlider, QTabWidget, QVBoxLayout, QWidget,
)
import threading

from macos_ui import sf_icon
from .book_analyzer import analyze_full_book
from .sound_catalog import AMBIENCES, SFX_CATALOG, SPACES

CLONE_PROMPTS = [
    ("Narración y Misterio", "«Aquella noche de lluvia, cuando el reloj antiguo marcó las doce campanadas, abrí despacio la puerta de madera y pregunté en voz baja: ¿Quién camina entre las sombras de este salón?»"),
    ("Diálogo Nocturno", "«No tengas miedo —susurró Elena mientras sostenía la lámpara—. Cada libro guarda una voz viva esperando a que alguien se atreva a escucharla.»"),
    ("Crónica Épica", "«Al amanecer, las campanas de la catedral resonaron sobre el valle entero mientras el viento frío anunciaba el inicio de un viaje inolvidable.»"),
]

DIALOG_QSS = """
QDialog { background: #101522; color: #F4F6FA; }
QLabel { color: #E2E8F0; }
QTabWidget::pane { border: 1px solid rgba(255,255,255,0.12); border-radius: 12px; background: #141B2D; }
QTabBar::tab { background: rgba(255,255,255,0.06); color: #CBD5E1; padding: 8px 16px; border-radius: 8px; margin: 4px; font-weight: 700; }
QTabBar::tab:selected { background: #F59E0B; color: #0B0D14; }
QPushButton { background: rgba(255,255,255,0.09); color: #F8FAFC; border: 1px solid rgba(255,255,255,0.14); border-radius: 9px; padding: 7px 12px; font-weight: 600; }
QPushButton:hover { background: rgba(245,158,11,0.28); border-color: #F59E0B; }
QPushButton[primary="true"] { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #F59E0B,stop:1 #EC4899); color: #fff; border: none; font-weight: 800; }
QComboBox, QLineEdit { background: #182238; color: #F8FAFC; border: 1px solid rgba(255,255,255,0.16); border-radius: 8px; padding: 6px 10px; }
"""


class SoundGalleryDialog(QDialog):
    """28 Musical Ambiences + 16 Acoustic Spaces + 40 Live Foley SFX Soundboard."""

    def __init__(self, audio_engine, on_select_bg, on_settings_changed, parent=None):
        super().__init__(parent)
        self.audio = audio_engine
        self.on_select_bg = on_select_bg
        self.on_settings_changed = on_settings_changed
        self.setWindowTitle("Estudio Sonoro · Fondos (28), Espacios (16) y 40 SFX")
        self.resize(880, 620)
        self.setStyleSheet(DIALOG_QSS)

        root = QVBoxLayout(self)
        hdr = QLabel("Estudio Sonoro · 28 Ambientes Musicales · 16 Espacios Acústicos · 40 Efectos Foley")
        hdr.setStyleSheet("font-size: 15px; font-weight: 800; color: #FBBF24;")
        root.addWidget(hdr)

        # Quick Audio Mixer Bar inside modal
        mix = QHBoxLayout()
        self.chk_auto_sfx = QCheckBox("Disparar SFX automáticos al leer acciones del libro")
        self.chk_auto_sfx.setChecked(self.audio.sfx_on)
        self.chk_auto_sfx.toggled.connect(self._on_sfx_toggle)
        mix.addWidget(self.chk_auto_sfx, 1)

        mix.addWidget(QLabel("Vol. Fondo:"))
        self.sl_amb = QSlider(Qt.Horizontal)
        self.sl_amb.setRange(0, 80)
        self.sl_amb.setValue(self.audio.ambience_vol)
        self.sl_amb.setFixedWidth(100)
        self.sl_amb.valueChanged.connect(self._on_amb_vol)
        mix.addWidget(self.sl_amb)

        mix.addWidget(QLabel("Vol. SFX:"))
        self.sl_sfx = QSlider(Qt.Horizontal)
        self.sl_sfx.setRange(10, 100)
        self.sl_sfx.setValue(self.audio.sfx_vol)
        self.sl_sfx.setFixedWidth(100)
        self.sl_sfx.valueChanged.connect(self._on_sfx_vol)
        mix.addWidget(self.sl_sfx)
        root.addLayout(mix)

        tabs = QTabWidget(self)
        tabs.addTab(self._build_ambience_tab(), sf_icon("music", size=14, color="#F8FAFC"), "28 Ambientes Musicales")
        tabs.addTab(self._build_spaces_tab(), sf_icon("sliders", size=14, color="#F8FAFC"), "16 Espacios Acústicos")
        tabs.addTab(self._build_sfx_tab(), sf_icon("sound", size=14, color="#F8FAFC"), "Mesa de 40 SFX (En Vivo)")
        root.addWidget(tabs, 1)

        foot = QHBoxLayout()
        btn_stop_bg = QPushButton(" Silenciar Fondo")
        btn_stop_bg.setIcon(sf_icon("volume_mute", size=14, color="#F8FAFC"))
        btn_stop_bg.clicked.connect(self.audio.stop_background)
        btn_close = QPushButton(" Listo")
        btn_close.setIcon(sf_icon("check", size=14, color="#FFFFFF"))
        btn_close.setProperty("primary", "true")
        btn_close.clicked.connect(self.accept)
        foot.addWidget(btn_stop_bg)
        foot.addStretch(1)
        foot.addWidget(btn_close)
        root.addLayout(foot)

    def _scrollable_grid(self, items: list[tuple[str, str]], on_click, cols: int = 3) -> QScrollArea:
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.NoFrame)
        box = QWidget()
        grid = QGridLayout(box)
        grid.setSpacing(8)
        for i, (tid, lbl) in enumerate(items):
            btn = QPushButton(lbl)
            btn.setMinimumHeight(42)
            btn.clicked.connect(lambda _=False, key=tid: on_click(key))
            grid.addWidget(btn, i // cols, i % cols)
        area.setWidget(box)
        return area

    def _build_ambience_tab(self) -> QWidget:
        items = [("auto", "Automático por Escena (IA)")] + [(aid, lbl) for aid, lbl, _ in AMBIENCES]
        return self._scrollable_grid(items, lambda k: self.on_select_bg(k, True), cols=3)

    def _build_spaces_tab(self) -> QWidget:
        items = [(f"space:{sid}", lbl) for sid, lbl in SPACES]
        return self._scrollable_grid(items, lambda k: self.on_select_bg(k, True), cols=3)

    def _build_sfx_tab(self) -> QWidget:
        items = [(sid, lbl) for sid, lbl, _ in SFX_CATALOG]
        return self._scrollable_grid(items, lambda k: self.audio.play_sfx(k), cols=4)

    def _on_sfx_toggle(self, val: bool) -> None:
        self.audio.sfx_on = val
        self.on_settings_changed()

    def _on_amb_vol(self, val: int) -> None:
        self.audio.ambience_vol = int(val)
        self.on_settings_changed()

    def _on_sfx_vol(self, val: int) -> None:
        self.audio.sfx_vol = int(val)
        self.on_settings_changed()


class BookAnalysisDialog(QDialog):
    """Pre-listening AI progress modal that analyzes POV, gender, aliases & voice/pitch cast before playback."""

    _prog_sig = pyqtSignal(int, str)
    _done_sig = pyqtSignal(dict)

    def __init__(self, book: dict, narrator_voice_id: str = "", parent=None):
        super().__init__(parent)
        self.book = book
        self.narrator_voice_id = narrator_voice_id
        self.analysis: dict | None = None
        self.setWindowTitle("Analizando Libro y Reparto con IA…")
        self.setFixedSize(540, 210)
        self.setStyleSheet(DIALOG_QSS)

        self._prog_sig.connect(self._on_progress)
        self._done_sig.connect(self._on_done)

        root = QVBoxLayout(self)
        root.setSpacing(12)
        title = QLabel(f"Preparando «{book.get('title', 'Libro')}» antes de escuchar")
        title.setStyleSheet("font-size: 14.5px; font-weight: 800; color: #FBBF24;")
        title.setWordWrap(True)
        root.addWidget(title)

        self.lbl_stage = QLabel("Iniciando lectura profunda de capítulos, perspectiva y personajes…")
        self.lbl_stage.setStyleSheet("color: #38BDF8; font-size: 12px;")
        self.lbl_stage.setWordWrap(True)
        root.addWidget(self.lbl_stage)

        self.bar = QProgressBar(self)
        self.bar.setRange(0, 100)
        self.bar.setValue(5)
        self.bar.setStyleSheet(
            "QProgressBar { background: #182238; border: 1px solid rgba(255,255,255,0.16); border-radius: 8px; height: 20px; text-align: center; color: #fff; font-weight: 700; }"
            "QProgressBar::chunk { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #F59E0B,stop:1 #EC4899); border-radius: 7px; }"
        )
        root.addWidget(self.bar)

        self.lbl_hint = QLabel("Detectando si el narrador es protagonista (1ª/3ª persona), género ♂/♀, alias y tonos humanos…")
        self.lbl_hint.setStyleSheet("color: #94A3B8; font-size: 11px;")
        root.addWidget(self.lbl_hint)

        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        res = analyze_full_book(
            self.book,
            narrator_voice_id=self.narrator_voice_id,
            progress_cb=lambda p, m: self._prog_sig.emit(p, m),
        )
        self._done_sig.emit(res)

    def _on_progress(self, pct: int, msg: str) -> None:
        self.bar.setValue(pct)
        self.lbl_stage.setText(msg)

    def _on_done(self, res: dict) -> None:
        self.analysis = res
        self.bar.setValue(100)
        QTimer.singleShot(320, self.accept)


class CastStudioDialog(QDialog):
    """Assign a distinct real human neural/cloned voice, pitch and speed to each analyzed character."""

    def __init__(self, cast: dict[str, dict], voices: list[dict], audio_engine, analysis: dict | None = None, on_reanalyze=None, parent=None):
        super().__init__(parent)
        self.cast = cast
        self.voices = voices
        self.audio = audio_engine
        self.rows: dict[str, tuple[QComboBox, QSlider, QComboBox]] = {}
        self.setWindowTitle("Reparto de Voces IA · Asignación por Personaje")
        self.resize(820, 560)
        self.setStyleSheet(DIALOG_QSS)

        root = QVBoxLayout(self)
        title = QLabel("Reparto Dramático del Libro (Voces Humanas Supertonic + Kokoro + Tonos)")
        title.setStyleSheet("font-size: 15px; font-weight: 800; color: #FBBF24;")
        root.addWidget(title)

        if analysis and analysis.get("summary_note"):
            intel = QLabel(f"{analysis.get('ai_model', 'IA')}: {analysis['summary_note']}")
            intel.setWordWrap(True)
            intel.setStyleSheet("background: rgba(56,189,248,0.14); border: 1px solid rgba(56,189,248,0.35); border-radius: 10px; padding: 8px 12px; color: #E0F2FE; font-weight: 700; font-size: 12px;")
            root.addWidget(intel)
        else:
            sub = QLabel("Asigna una voz humana diferente, tono (semitonos) y velocidad a cada personaje y pruébala en vivo.")
            sub.setStyleSheet("font-size: 12px; color: #94A3B8;")
            root.addWidget(sub)

        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.NoFrame)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setSpacing(10)

        for name, info in cast.items():
            row = QHBoxLayout()
            g_sym = "♀" if info.get("gender") == "F" else "♂"
            disp = info.get("name", name)
            badge = QLabel(f"● {g_sym} {disp}")
            badge.setFixedWidth(175)
            badge.setToolTip(str(info.get("role_desc") or ""))
            badge.setStyleSheet(f"color: {info.get('color', '#38BDF8')}; font-weight: 800; font-size: 12.5px;")
            row.addWidget(badge)

            v_combo = QComboBox()
            for v in voices:
                tag = "★" if v.get("custom") else ("♀" if v.get("gender") == "F" else "♂")
                v_combo.addItem(f"{tag} {v.get('label', v['id'])}", v["id"])
            idx = v_combo.findData(info.get("voice_id"))
            if idx >= 0:
                v_combo.setCurrentIndex(idx)
            row.addWidget(v_combo, 1)

            p_lbl = QLabel(f"{float(info.get('pitch', 0.0)):+.1f}st")
            p_lbl.setFixedWidth(44)
            p_slider = QSlider(Qt.Horizontal)
            p_slider.setRange(-60, 60)
            p_slider.setValue(int(round(float(info.get("pitch", 0.0)) * 10)))
            p_slider.setFixedWidth(90)
            p_slider.valueChanged.connect(lambda val, lbl=p_lbl: lbl.setText(f"{val / 10.0:+.1f}st"))
            row.addWidget(QLabel("Tono:"))
            row.addWidget(p_slider)
            row.addWidget(p_lbl)

            s_combo = QComboBox()
            for sp in (0.85, 0.95, 1.0, 1.05, 1.15, 1.25):
                s_combo.addItem(f"{sp:.2f}×", sp)
            cur_sp = float(info.get("speed", 1.0))
            best_i = min(range(s_combo.count()), key=lambda i: abs(float(s_combo.itemData(i)) - cur_sp))
            s_combo.setCurrentIndex(best_i)
            row.addWidget(s_combo)

            btn_test = QPushButton(" Probar")
            btn_test.setIcon(sf_icon("play", size=13, color="#F8FAFC"))
            btn_test.clicked.connect(
                lambda _=False, n=name, vc=v_combo, ps=p_slider, sc=s_combo: self.audio.preview_voice(
                    str(vc.currentData() or ""),
                    f"Hola, soy {n}. Escucha cómo suena mi voz en este capítulo.",
                    pitch=ps.value() / 10.0,
                    speed=float(sc.currentData() or 1.0),
                )
            )
            row.addWidget(btn_test)
            lay.addLayout(row)
            self.rows[name] = (v_combo, p_slider, s_combo)

        lay.addStretch(1)
        area.setWidget(inner)
        root.addWidget(area, 1)

        foot = QHBoxLayout()
        if on_reanalyze:
            btn_re = QPushButton(" Re-analizar con IA")
            btn_re.setIcon(sf_icon("sparkles", size=14, color="#F8FAFC"))
            btn_re.clicked.connect(lambda: (self.reject(), on_reanalyze()))
            foot.addWidget(btn_re)
        btn_cancel = QPushButton("Cancelar")
        btn_cancel.clicked.connect(self.reject)
        btn_save = QPushButton(" Guardar Reparto")
        btn_save.setIcon(sf_icon("check", size=14, color="#FFFFFF"))
        btn_save.setProperty("primary", "true")
        btn_save.clicked.connect(self.accept)
        foot.addStretch(1)
        foot.addWidget(btn_cancel)
        foot.addWidget(btn_save)
        root.addLayout(foot)

    def result_overrides(self) -> dict[str, dict]:
        out: dict[str, dict] = {}
        for name, (vc, ps, sc) in self.rows.items():
            out[name] = {
                "voice_id": str(vc.currentData() or ""),
                "pitch": round(ps.value() / 10.0, 1),
                "speed": float(sc.currentData() or 1.0),
            }
        return out


class VoiceCloneDialog(QDialog):
    """Record or import a voice sample and create a custom LeoraOS/Aitana cloned voice."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Estudio de Clonación de Voz · LeoraAudiobooks")
        self.resize(620, 440)
        self.setStyleSheet(DIALOG_QSS)
        self._sample_path = ""
        self._rec_proc: subprocess.Popen | None = None
        self._rec_tmp = Path(tempfile.gettempdir()) / "leora_ab_clone_sample.wav"

        root = QVBoxLayout(self)
        h = QLabel("Crear o Clonar Voz Propia (Integrado con Aitana & LeoraOS)")
        h.setStyleSheet("font-size: 15px; font-weight: 800; color: #FBBF24;")
        root.addWidget(h)

        r1 = QHBoxLayout()
        r1.addWidget(QLabel("Nombre de la voz:"))
        self.ed_name = QLineEdit()
        self.ed_name.setPlaceholderText("Ej. Mi Voz Narrador, Voz Abuelo, Protagonista…")
        r1.addWidget(self.ed_name, 1)
        root.addLayout(r1)

        r2 = QHBoxLayout()
        r2.addWidget(QLabel("Guion sugerido (12s):"))
        self.cb_prompt = QComboBox()
        for lbl, txt in CLONE_PROMPTS:
            self.cb_prompt.addItem(lbl, txt)
        self.cb_prompt.currentIndexChanged.connect(lambda: self.lbl_prompt.setText(str(self.cb_prompt.currentData())))
        r2.addWidget(self.cb_prompt, 1)
        root.addLayout(r2)

        self.lbl_prompt = QLabel(CLONE_PROMPTS[0][1])
        self.lbl_prompt.setWordWrap(True)
        self.lbl_prompt.setStyleSheet("background: rgba(255,255,255,0.06); padding: 12px; border-radius: 10px; font-style: italic;")
        root.addWidget(self.lbl_prompt)

        r3 = QHBoxLayout()
        self.btn_rec = QPushButton(" Grabar con Micrófono (12 s)")
        self.btn_rec.setIcon(sf_icon("mic", size=14, color="#FFFFFF"))
        self.btn_rec.setProperty("primary", "true")
        self.btn_rec.clicked.connect(self._toggle_record)
        btn_file = QPushButton(" Importar Audio (.wav / .mp3)")
        btn_file.setIcon(sf_icon("folder_plus", size=14, color="#F8FAFC"))
        btn_file.clicked.connect(self._pick_audio)
        r3.addWidget(self.btn_rec)
        r3.addWidget(btn_file)
        root.addLayout(r3)

        self.lbl_status = QLabel("Graba tu voz leyendo el texto o importa un clip limpio de 10-20 segundos.")
        self.lbl_status.setStyleSheet("color: #38BDF8; font-size: 12px;")
        root.addWidget(self.lbl_status)

        r4 = QHBoxLayout()
        r4.addWidget(QLabel("Motor base:"))
        self.cb_engine = QComboBox()
        self.cb_engine.addItem("Supertonic 2 · Masculina Cálida (M1)", ("supertonic", "supertonic:M1"))
        self.cb_engine.addItem("Supertonic 2 · Femenina Cálida (F1)", ("supertonic", "supertonic:F1"))
        self.cb_engine.addItem("Kokoro Neuronal · Masculina (Alex)", ("kokoro", "kokoro:em_alex"))
        self.cb_engine.addItem("Kokoro Neuronal · Femenina (Dora)", ("kokoro", "kokoro:ef_dora"))
        r4.addWidget(self.cb_engine, 1)
        root.addLayout(r4)

        root.addStretch(1)
        foot = QHBoxLayout()
        btn_cancel = QPushButton("Cancelar")
        btn_cancel.clicked.connect(self.reject)
        self.btn_save = QPushButton(" Analizar Timbre y Guardar Voz")
        self.btn_save.setIcon(sf_icon("sparkles", size=14, color="#FFFFFF"))
        self.btn_save.setProperty("primary", "true")
        self.btn_save.clicked.connect(self._save_voice)
        foot.addStretch(1)
        foot.addWidget(btn_cancel)
        foot.addWidget(self.btn_save)
        root.addLayout(foot)

    def _toggle_record(self) -> None:
        if self._rec_proc is not None and self._rec_proc.poll() is None:
            self._stop_recording()
            return
        cmd = None
        if shutil.which("arecord"):
            cmd = ["arecord", "-q", "-d", "12", "-f", "S16_LE", "-r", "24000", "-c", "1", str(self._rec_tmp)]
        elif shutil.which("ffmpeg"):
            cmd = ["ffmpeg", "-y", "-f", "pulse", "-i", "default", "-t", "12", "-ac", "1", "-ar", "24000", str(self._rec_tmp)]
        if not cmd:
            self.lbl_status.setText("No se encontró grabadora (arecord/ffmpeg). Usa 'Importar Audio'.")
            return
        self._rec_proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.btn_rec.setText(" Detener Grabación…")
        self.btn_rec.setIcon(sf_icon("stop", size=14, color="#FFFFFF"))
        self.lbl_status.setText("Grabando… lee el guion con naturalidad (máx 12s).")
        QTimer.singleShot(12500, self._finish_recording_if_active)

    def _finish_recording_if_active(self) -> None:
        if self._rec_proc is not None:
            self._stop_recording()

    def _stop_recording(self) -> None:
        if self._rec_proc is not None and self._rec_proc.poll() is None:
            self._rec_proc.terminate()
            try:
                self._rec_proc.wait(timeout=2)
            except Exception:
                pass
        self._rec_proc = None
        self.btn_rec.setText(" Grabar con Micrófono (12 s)")
        self.btn_rec.setIcon(sf_icon("mic", size=14, color="#FFFFFF"))
        if self._rec_tmp.is_file() and self._rec_tmp.stat().st_size > 2000:
            self._sample_path = str(self._rec_tmp)
            self.lbl_status.setText(f"Grabación lista ({self._rec_tmp.stat().st_size // 1024} KB). Pulsa Guardar.")

    def _pick_audio(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Seleccionar audio de voz", "", "Audio (*.wav *.mp3 *.ogg *.m4a *.flac)")
        if p:
            self._sample_path = p
            self.lbl_status.setText(f"Audio cargado: {Path(p).name}")

    def _save_voice(self) -> None:
        name = self.ed_name.text().strip() or "Mi Voz Libro"
        if not self._sample_path:
            QMessageBox.warning(self, "Falta muestra", "Primero graba tu voz o importa un archivo de audio.")
            return
        for src_dir in (str(Path.home() / "Aitana/src"), "/opt/leoos/jarvis/src"):
            if Path(src_dir).is_dir() and src_dir not in sys.path:
                sys.path.insert(0, src_dir)
        try:
            import voice_profiles as vp
            eng, base_v = self.cb_engine.currentData()
            entry = vp.save_custom_voice(name, engine=eng, base_voice=base_v, sample_audio_path=self._sample_path)
            QMessageBox.information(self, "Voz creada", f"Voz '{entry['label']}' guardada y activada en tu catálogo.")
            self.accept()
        except Exception as exc:
            QMessageBox.warning(self, "Error al guardar voz", str(exc))
