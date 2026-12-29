"""Modular Responsive UI Layout Builder for LeoraAudiobooks (Clean Apple SF Symbols · Zero Emojis)."""
from __future__ import annotations

from PyQt5.QtCore import QSize, Qt
from PyQt5.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QListWidget, QPushButton,
    QSizePolicy, QSlider, QTextBrowser, QVBoxLayout,
)

from macos_ui import MacTrafficLights, sf_icon
from .sound_catalog import AMBIENCES, SPACES


def _compact_combo(cb: QComboBox, min_chars: int = 10, max_w: int = 0) -> QComboBox:
    cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    cb.setMinimumContentsLength(min_chars)
    cb.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
    if max_w > 0:
        cb.setMaximumWidth(max_w)
    return cb


def _clean_list(lw: QListWidget) -> QListWidget:
    lw.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    lw.setTextElideMode(Qt.ElideRight)
    return lw


def _sf_btn(w, text: str, sym: str, parent, *, primary: bool = False, size: int = 14) -> QPushButton:
    btn = QPushButton(f" {text}" if text else "", parent)
    btn.setProperty("class", "abPrimary" if primary else "abBtn")
    btn.setCursor(Qt.PointingHandCursor)
    btn.setIconSize(QSize(size, size))
    w._sf_btns.append((btn, sym, size, primary))
    return btn


def refresh_audiobooks_sf_icons(w, dark: bool) -> None:
    fg = "#F8FAFC" if dark else "#111827"
    for btn, sym, sz, is_primary in getattr(w, "_sf_btns", []):
        col = "#FFFFFF" if is_primary else fg
        btn.setIcon(sf_icon(sym, size=sz, color=col))
        btn.setIconSize(QSize(sz, sz))
    if hasattr(w, "brand_ico"):
        w.brand_ico.setPixmap(sf_icon("headphones", size=16, color=fg).pixmap(16, 16))


def build_audiobooks_ui(w) -> None:
    """Attach responsive sidebar, studio header, scene strip, reader and compact studio dock."""
    w._sf_btns = []
    root = QVBoxLayout(w)
    root.setContentsMargins(0, 0, 0, 0)
    w.shell = QFrame(w)
    w.shell.setObjectName("abShell")
    outer = QHBoxLayout(w.shell)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.setSpacing(0)

    outer.addWidget(_build_sidebar(w))

    right = QVBoxLayout()
    right.setContentsMargins(0, 0, 0, 0)
    right.setSpacing(0)
    right.addWidget(_build_topbar(w))
    right.addLayout(_build_scene_strip(w))

    body_wrap = QVBoxLayout()
    body_wrap.setContentsMargins(16, 8, 16, 8)
    w.reader = QTextBrowser(w.shell)
    w.reader.setObjectName("abReader")
    w.reader.setOpenLinks(False)
    w.reader.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
    body_wrap.addWidget(w.reader, 1)
    right.addLayout(body_wrap, 1)

    right.addWidget(_build_studio_dock(w))
    outer.addLayout(right, 1)
    root.addWidget(w.shell)


def _build_sidebar(w) -> QFrame:
    w.sidebar = QFrame(w.shell)
    w.sidebar.setObjectName("abSidebar")
    w.sidebar.setFixedWidth(238)
    sb = QVBoxLayout(w.sidebar)
    sb.setContentsMargins(12, 12, 12, 12)
    sb.setSpacing(7)

    hdr = QHBoxLayout()
    w.tl = MacTrafficLights(w, w.sidebar, on_maximize=w._toggle_max)
    hdr.addWidget(w.tl)
    hdr.addStretch(1)
    w.brand_ico = QLabel(w.sidebar)
    brand = QLabel("Audiobooks", w.sidebar)
    brand.setObjectName("abBrand")
    hdr.addWidget(w.brand_ico)
    hdr.addWidget(brand)
    sb.addLayout(hdr)

    btn_add = _sf_btn(w, "Abrir PDF / EPUB / TXT", "plus", w.sidebar, primary=True)
    btn_add.clicked.connect(w._import_book)
    sb.addWidget(btn_add)

    btn_drive = _sf_btn(w, "Catálogo Drive (1,081)", "cloud", w.sidebar)
    btn_drive.setToolTip("Explorar y descargar los 1,081 libros de tu Google Drive")
    btn_drive.clicked.connect(w._open_drive_catalog)
    sb.addWidget(btn_drive)

    l_lib = QLabel("BIBLIOTECA", w.sidebar)
    l_lib.setObjectName("abSecLbl")
    sb.addWidget(l_lib)
    w.book_list = _clean_list(QListWidget(w.sidebar))
    w.book_list.setMaximumHeight(112)
    w.book_list.currentRowChanged.connect(w._on_book_row)
    sb.addWidget(w.book_list)

    l_ch = QLabel("CAPÍTULOS", w.sidebar)
    l_ch.setObjectName("abSecLbl")
    sb.addWidget(l_ch)
    w.chap_list = _clean_list(QListWidget(w.sidebar))
    w.chap_list.currentRowChanged.connect(w._on_chap_row)
    sb.addWidget(w.chap_list, 1)

    cast_hdr = QHBoxLayout()
    l_cast = QLabel("REPARTO IA", w.sidebar)
    l_cast.setObjectName("abSecLbl")
    btn_cast_mini = _sf_btn(w, "Editar", "sliders", w.sidebar, size=12)
    btn_cast_mini.clicked.connect(w._open_cast_dialog)
    cast_hdr.addWidget(l_cast, 1)
    cast_hdr.addWidget(btn_cast_mini)
    sb.addLayout(cast_hdr)

    w.cast_list = _clean_list(QListWidget(w.sidebar))
    w.cast_list.setMaximumHeight(128)
    w.cast_list.itemDoubleClicked.connect(lambda _: w._open_cast_dialog())
    sb.addWidget(w.cast_list)
    return w.sidebar


def _build_topbar(w) -> QFrame:
    top = QFrame(w.shell)
    top.setObjectName("abTopBar")
    top.setFixedHeight(50)
    tl = QHBoxLayout(top)
    tl.setContentsMargins(14, 6, 14, 6)
    tl.setSpacing(6)

    w.title_lbl = QLabel("Leora Audiobooks", top)
    w.title_lbl.setStyleSheet("font-size: 13.5px; font-weight: 800;")
    w.title_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    w.title_lbl.setMinimumWidth(80)
    tl.addWidget(w.title_lbl, 1)

    btn_bib = _sf_btn(w, "Drive (1,081)", "cloud", top, primary=True)
    btn_bib.setToolTip("Abrir tu biblioteca de 1,081 libros de Google Drive")
    btn_bib.clicked.connect(w._open_drive_catalog)
    tl.addWidget(btn_bib)

    btn_gallery = _sf_btn(w, "Fondos y SFX", "sliders", top)
    btn_gallery.setToolTip("Galería de 28 ambientes, 16 espacios y mesa de 40 SFX")
    btn_gallery.clicked.connect(w._open_sound_gallery)
    tl.addWidget(btn_gallery)

    w.btn_cast = _sf_btn(w, "Reparto", "users", top)
    w.btn_cast.clicked.connect(w._open_cast_dialog)
    tl.addWidget(w.btn_cast)

    btn_clone = _sf_btn(w, "Clonar", "mic", top)
    btn_clone.setToolTip("Grabar o importar voz propia")
    btn_clone.clicked.connect(w._open_clone_dialog)
    tl.addWidget(btn_clone)

    w.view_combo = _compact_combo(QComboBox(top), min_chars=9, max_w=128)
    w.view_combo.addItem("Teleprompter", "teleprompter")
    w.view_combo.addItem("Hoja Libro", "book")
    w.view_combo.addItem("Modo Escena", "scene")
    w.view_combo.currentIndexChanged.connect(w._on_view_mode)
    tl.addWidget(w.view_combo)

    w.paper_combo = _compact_combo(QComboBox(top), min_chars=5, max_w=86)
    w.paper_combo.addItem("Noche", "night")
    w.paper_combo.addItem("Sepia", "sepia")
    w.paper_combo.addItem("Día", "day")
    idx_p = w.paper_combo.findData(w.paper_theme)
    if idx_p >= 0:
        w.paper_combo.setCurrentIndex(idx_p)
    w.paper_combo.currentIndexChanged.connect(w._on_paper_changed)
    tl.addWidget(w.paper_combo)

    for txt, fn in (("A−", lambda: w._change_font(-2)), ("A+", lambda: w._change_font(2))):
        b = QPushButton(txt, top)
        b.setProperty("class", "abBtn")
        b.setStyleSheet("padding: 4px 6px;")
        b.setFixedWidth(36)
        b.clicked.connect(fn)
        tl.addWidget(b)

    btn_mark = _sf_btn(w, "", "bookmark", top, size=14)
    btn_mark.setStyleSheet("padding: 4px 6px;")
    btn_mark.setFixedWidth(36)
    btn_mark.setToolTip("Guardar marcador en este párrafo")
    btn_mark.clicked.connect(w._save_bookmark)
    tl.addWidget(btn_mark)
    return top


def _build_scene_strip(w) -> QHBoxLayout:
    strip = QHBoxLayout()
    strip.setContentsMargins(16, 6, 16, 0)
    strip.setSpacing(8)
    w.speaker_lbl = QLabel("Narrador", w.shell)
    w.speaker_lbl.setStyleSheet("font-size: 12px; font-weight: 800;")
    w.speaker_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    w.mood_lbl = QLabel("Lectura Serena", w.shell)
    w.mood_lbl.setObjectName("abMoodPill")
    w.sfx_badge = QLabel("SFX: Listo", w.shell)
    w.sfx_badge.setObjectName("abMoodPill")
    strip.addWidget(w.speaker_lbl, 1)
    strip.addWidget(w.mood_lbl)
    strip.addWidget(w.sfx_badge)
    return strip


def _build_studio_dock(w) -> QFrame:
    dock = QFrame(w.shell)
    dock.setObjectName("abDock")
    dock_v = QVBoxLayout(dock)
    dock_v.setContentsMargins(14, 8, 14, 10)
    dock_v.setSpacing(6)

    row1 = QHBoxLayout()
    row1.setSpacing(6)
    btn_prev = _sf_btn(w, "", "prev", dock, size=14)
    btn_prev.setFixedWidth(36)
    btn_prev.clicked.connect(w._prev_segment)
    w.btn_play = _sf_btn(w, "Escuchar", "play", dock, primary=True, size=14)
    w.btn_play.clicked.connect(w._toggle_play)
    btn_next = _sf_btn(w, "", "next", dock, size=14)
    btn_next.setFixedWidth(36)
    btn_next.clicked.connect(w._next_segment)
    row1.addWidget(btn_prev)
    row1.addWidget(w.btn_play)
    row1.addWidget(btn_next)

    row1.addWidget(QLabel("Voz:", dock))
    w.voice_combo = _compact_combo(QComboBox(dock), min_chars=12, max_w=260)
    w.voice_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    w._populate_voice_combo()
    w.voice_combo.currentIndexChanged.connect(w._on_narrator_voice)
    row1.addWidget(w.voice_combo, 1)

    row1.addWidget(QLabel("Tono:", dock))
    w.pitch_slider = QSlider(Qt.Horizontal, dock)
    w.pitch_slider.setRange(-60, 60)
    w.pitch_slider.setValue(int(round(w.audio.pitch_offset * 10)))
    w.pitch_slider.setFixedWidth(68)
    w.pitch_val_lbl = QLabel(f"{w.audio.pitch_offset:+.1f}st", dock)
    w.pitch_val_lbl.setFixedWidth(40)
    w.pitch_slider.valueChanged.connect(w._on_pitch_changed)
    row1.addWidget(w.pitch_slider)
    row1.addWidget(w.pitch_val_lbl)

    w.speed_combo = _compact_combo(QComboBox(dock), min_chars=5, max_w=74)
    for sp in (0.75, 0.85, 0.95, 1.0, 1.1, 1.25, 1.4, 1.55):
        w.speed_combo.addItem(f"{sp}×", sp)
    best_sp = min(range(w.speed_combo.count()), key=lambda i: abs(float(w.speed_combo.itemData(i)) - w.audio.speed))
    w.speed_combo.setCurrentIndex(best_sp)
    w.speed_combo.currentIndexChanged.connect(w._on_speed_changed)
    row1.addWidget(w.speed_combo)
    dock_v.addLayout(row1)

    row2 = QHBoxLayout()
    row2.setSpacing(6)
    row2.addWidget(QLabel("Fondo:", dock))
    w.bg_combo = _compact_combo(QComboBox(dock), min_chars=14, max_w=270)
    w.bg_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    w.bg_combo.addItem("Automático por Escena (28)", "auto")
    for aid, lbl, _ in AMBIENCES:
        w.bg_combo.addItem(lbl, aid)
    for sid, lbl in SPACES:
        w.bg_combo.addItem(f"Espacio · {lbl}", f"space:{sid}")
    idx_bg = w.bg_combo.findData(w.audio.manual_bg_id)
    if idx_bg >= 0:
        w.bg_combo.setCurrentIndex(idx_bg)
    w.bg_combo.currentIndexChanged.connect(w._on_bg_combo)
    row2.addWidget(w.bg_combo, 1)

    w.btn_amb = _sf_btn(w, "Música", "music" if w.audio.ambience_on else "volume_mute", dock, size=14)
    w.btn_amb.clicked.connect(w._toggle_ambience)
    row2.addWidget(w.btn_amb)

    w.amb_slider = QSlider(Qt.Horizontal, dock)
    w.amb_slider.setRange(0, 80)
    w.amb_slider.setValue(w.audio.ambience_vol)
    w.amb_slider.setFixedWidth(58)
    w.amb_slider.valueChanged.connect(w._on_amb_vol)
    row2.addWidget(w.amb_slider)

    w.btn_sfx = _sf_btn(w, "SFX", "sound" if w.audio.sfx_on else "volume_mute", dock, size=14)
    w.btn_sfx.clicked.connect(w._toggle_sfx)
    row2.addWidget(w.btn_sfx)

    w.sfx_slider = QSlider(Qt.Horizontal, dock)
    w.sfx_slider.setRange(10, 100)
    w.sfx_slider.setValue(w.audio.sfx_vol)
    w.sfx_slider.setFixedWidth(54)
    w.sfx_slider.valueChanged.connect(w._on_sfx_vol)
    row2.addWidget(w.sfx_slider)

    w.sleep_combo = _compact_combo(QComboBox(dock), min_chars=5, max_w=82)
    for mins, lbl in ((0, "Sueño Off"), (15, "15 min"), (30, "30 min"), (60, "60 min")):
        w.sleep_combo.addItem(lbl, mins)
    w.sleep_combo.currentIndexChanged.connect(w._on_sleep_changed)
    row2.addWidget(w.sleep_combo)
    dock_v.addLayout(row2)
    return dock
