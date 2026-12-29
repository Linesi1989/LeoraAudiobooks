"""Google Drive 1,081-Book Offline-Cached Library Catalog & Modal for LeoraAudiobooks."""
from __future__ import annotations

import json
from pathlib import Path
import re
import threading
import urllib.parse
import urllib.request

from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMessageBox, QPushButton, QVBoxLayout,
)

from macos_ui import sf_icon
from .dialogs import DIALOG_QSS
from .parser import parse_book_file

CATALOG_FILE = Path(__file__).resolve().parent / "drive_catalog.json"
VAULT_DIR = Path.home() / ".local/share/leoos/audiobooks/vault"
_UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"


def load_drive_catalog() -> list[dict]:
    if not CATALOG_FILE.is_file():
        return []
    try:
        data = json.loads(CATALOG_FILE.read_text(encoding="utf-8"))
        books = data.get("books", data) if isinstance(data, dict) else data
        return books if isinstance(books, list) else []
    except Exception:
        return []


def download_drive_book(entry: dict) -> Path:
    """Download a book from Leonardo's Drive catalog into the local offline vault (or return cached)."""
    fid = re.sub(r"[^a-zA-Z0-9_-]", "", str(entry.get("id") or ""))
    if not fid:
        raise ValueError("Libro sin ID válido de Google Drive.")
    ext = re.sub(r"[^a-z0-9]", "", str(entry.get("ext") or "epub").lower()) or "epub"
    VAULT_DIR.mkdir(parents=True, exist_ok=True)
    cached = VAULT_DIR / f"{fid}.{ext}"
    if cached.is_file() and cached.stat().st_size > 1024:
        return cached

    urls = [
        f"https://drive.usercontent.google.com/download?id={urllib.parse.quote(fid)}&export=download&confirm=t",
        f"https://drive.google.com/uc?export=download&id={urllib.parse.quote(fid)}&confirm=t",
    ]
    last_err = "No se pudo descargar desde Google Drive."
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": _UA})
            with urllib.request.urlopen(req, timeout=25) as resp:
                raw = resp.read()
                ct = (resp.headers.get("Content-Type") or "").lower()
            head = raw[:320].decode("utf-8", errors="ignore").lower()
            if "text/html" in ct and ("<html" in head or "<!doctype" in head):
                m = re.search(r'name="uuid"\s+value="([^"]+)"', raw.decode("utf-8", errors="ignore"))
                if m:
                    c_url = f"https://drive.usercontent.google.com/download?id={urllib.parse.quote(fid)}&export=download&confirm=t&uuid={urllib.parse.quote(m.group(1))}"
                    req2 = urllib.request.Request(c_url, headers={"User-Agent": _UA})
                    with urllib.request.urlopen(req2, timeout=25) as r2:
                        raw = r2.read()
            if len(raw) > 1024 and not raw[:16].lstrip().lower().startswith(b"<!doctype"):
                tmp = cached.with_suffix(".tmp")
                tmp.write_bytes(raw)
                tmp.replace(cached)
                return cached
        except Exception as exc:
            last_err = str(exc)
    raise RuntimeError(last_err)


class DriveCatalogDialog(QDialog):
    """Searchable 1,081-book Drive Library with A-Z filter and 1-click download into LeoraAudiobooks."""

    _download_ok = pyqtSignal(dict)
    _download_err = pyqtSignal(str)

    def __init__(self, on_book_ready, parent=None):
        super().__init__(parent)
        self.on_book_ready = on_book_ready
        self.all_books = load_drive_catalog()
        self.filtered: list[dict] = []
        self.active_letter = ""

        self.setWindowTitle(f"Biblioteca Drive · {len(self.all_books):,} Libros")
        self.resize(820, 580)
        self.setStyleSheet(DIALOG_QSS)

        self._download_ok.connect(self._on_dl_ok)
        self._download_err.connect(self._on_dl_err)

        root = QVBoxLayout(self)
        hdr = QLabel(f"Biblioteca Interna de tu Drive ({len(self.all_books):,} libros EPUB/PDF listos offline)")
        hdr.setStyleSheet("font-size: 14.5px; font-weight: 800; color: #FBBF24;")
        root.addWidget(hdr)

        search_row = QHBoxLayout()
        self.ed_search = QLineEdit()
        self.ed_search.setPlaceholderText("Buscar por título, autor o saga (Agatha Christie, Ender, Verne, Poe, Caballo de Troya…)")
        self.ed_search.textChanged.connect(self._refresh_filter)
        btn_all = QPushButton("Todos")
        btn_all.clicked.connect(lambda: self._set_letter(""))
        search_row.addWidget(self.ed_search, 1)
        search_row.addWidget(btn_all)
        root.addLayout(search_row)

        # Compact A-Z filter bar (2 rows of 13 letters)
        for chunk in ("ABCDEFGHIJKLM", "NOPQRSTUVWXYZ"):
            row = QHBoxLayout()
            row.setSpacing(3)
            for ch in chunk:
                b = QPushButton(ch)
                b.setFixedWidth(30)
                b.setStyleSheet("padding: 3px 0px; font-size: 11px;")
                b.clicked.connect(lambda _=False, c=ch: self._set_letter(c))
                row.addWidget(b)
            row.addStretch(1)
            root.addLayout(row)

        self.lbl_info = QLabel("")
        self.lbl_info.setStyleSheet("color: #38BDF8; font-size: 12px; font-weight: 600;")
        root.addWidget(self.lbl_info)

        self.list_w = QListWidget()
        self.list_w.setStyleSheet("background: #141B2D; border: 1px solid rgba(255,255,255,0.12); border-radius: 10px; padding: 6px;")
        self.list_w.itemDoubleClicked.connect(lambda _: self._download_selected())
        root.addWidget(self.list_w, 1)

        foot = QHBoxLayout()
        self.lbl_status = QLabel("Haz doble clic o pulsa Descargar para abrir un libro con reparto multi-voz.")
        self.lbl_status.setStyleSheet("color: #94A3B8; font-size: 11.5px;")
        self.btn_dl = QPushButton(" Descargar y Abrir Libro")
        self.btn_dl.setIcon(sf_icon("download", size=14, color="#FFFFFF"))
        self.btn_dl.setProperty("primary", "true")
        self.btn_dl.clicked.connect(self._download_selected)
        btn_close = QPushButton("Cerrar")
        btn_close.clicked.connect(self.reject)
        foot.addWidget(self.lbl_status, 1)
        foot.addWidget(self.btn_dl)
        foot.addWidget(btn_close)
        root.addLayout(foot)

        self._refresh_filter()

    def _set_letter(self, ch: str) -> None:
        self.active_letter = ch
        self._refresh_filter()

    def _refresh_filter(self) -> None:
        q = self.ed_search.text().strip().lower()
        let = self.active_letter
        out = []
        for b in self.all_books:
            if let and str(b.get("letter") or "").upper() != let:
                continue
            if q:
                hay = f"{b.get('title', '')} {b.get('author', '')} {b.get('series', '')} {b.get('fileName', '')}".lower()
                if q not in hay:
                    continue
            out.append(b)
        self.filtered = out
        self.list_w.clear()
        shown = out[:250]
        for b in shown:
            fid = re.sub(r"[^a-zA-Z0-9_-]", "", str(b.get("id") or ""))
            ext = re.sub(r"[^a-z0-9]", "", str(b.get("ext") or "epub").lower()) or "epub"
            cached = (VAULT_DIR / f"{fid}.{ext}").is_file()
            ser = f" [{b['series']}]" if b.get("series") else ""
            item = QListWidgetItem(
                sf_icon("check" if cached else "cloud", size=14, color="#34D399" if cached else "#94A3B8"),
                f"{b.get('title', 'Sin título')} — {b.get('author', '')}{ser}",
            )
            self.list_w.addItem(item)
        extra = f" (mostrando primeros 250; escribe para filtrar)" if len(out) > 250 else ""
        self.lbl_info.setText(f"Encontrados {len(out):,} libros{extra}")

    def _download_selected(self) -> None:
        row = self.list_w.currentRow()
        if not (0 <= row < len(self.filtered)):
            return
        entry = self.filtered[row]
        self.btn_dl.setEnabled(False)
        self.lbl_status.setText(f"Descargando «{entry.get('title', 'Libro')}» desde tu Drive…")

        def _work():
            try:
                path = download_drive_book(entry)
                parsed = parse_book_file(str(path))
                if entry.get("title"):
                    parsed["title"] = str(entry["title"])
                if entry.get("author"):
                    parsed["author"] = str(entry["author"])
                parsed["id"] = f"drive:{entry.get('id')}"
                self._download_ok.emit(parsed)
            except Exception as exc:
                self._download_err.emit(str(exc))

        threading.Thread(target=_work, daemon=True).start()

    def _on_dl_ok(self, book: dict) -> None:
        self.btn_dl.setEnabled(True)
        self.on_book_ready(book)
        self.accept()

    def _on_dl_err(self, msg: str) -> None:
        self.btn_dl.setEnabled(True)
        self.lbl_status.setText("Error en descarga.")
        QMessageBox.warning(self, "Error al descargar libro", msg)
