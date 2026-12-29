"""Book parser for LeoraAudiobooks (PDF, EPUB .xml/.xhtml, TXT/MD) with running-header & footnote stripping."""
from __future__ import annotations

from collections import Counter
from pathlib import Path
import re
import shutil
import subprocess
import warnings
import zipfile

from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

_CHAPTER_RE = re.compile(
    r"^(?:cap[ií]tulo|chapter|parte|pr[oó]logo|ep[ií]logo|acto|escena)\b.*$",
    re.IGNORECASE,
)
_PAGE_NUM_RE = re.compile(
    r"^\s*(?:[-—–·•]*\s*(?:p[aá]g(?:ina)?\.?\s*)?\d{1,4}(?:\s*(?:de|/)\s*\d{1,4})?\s*[-—–·•]*|[ivxlcdm]{1,6})\s*$",
    re.IGNORECASE,
)
_BOILERPLATE_RE = re.compile(
    r"(?:www\.[a-z0-9.-]+|https?://|epublibre|elejandria|lectulandia|ebookelo|bajalibros|"
    r"todos\s+los\s+derechos\s+reservados|copyright\s*©|i\.?s\.?b\.?n\.?\s*:|"
    r"libro\s+descargado\s+en|obra\s+de\s+dominio\s+p[úu]blico|maquetaci[óo]n|digitalizado\s+por)",
    re.IGNORECASE,
)
_FOOTNOTE_PARA_RE = re.compile(
    r"^\s*(?:\[\d{1,3}\]|\(\d{1,3}\)|[*†‡]+|n\.?\s*del\s*[tea]\.?[:.\s]|nota\s+del\s+(?:traductor|editor|autor)|"
    r"\d{1,3}[.)]\s+(?:n\.?\s*del|nota|en\s+el\s+original|v[ée]ase|del\s+(?:ingl[ée]s|franc[ée]s|lat[íi]n|alem[áa]n|italiano)|lit\.|se\s+refiere|alusi[óo]n|cf\.))",
    re.IGNORECASE,
)
_INLINE_FN_RE = re.compile(r"(?:\[\d{1,3}\]|\(\d{1,3}\)|[¹²³⁴⁵⁶⁷⁸⁹⁰]+|[†‡]+|(?<=\w)\*(?=\s|[.,;:!?]|$))")


def _norm_header_key(line: str) -> str:
    s = re.sub(r"\d+", "", line).strip(" -—–·•|:,.").lower()
    return re.sub(r"\s+", " ", s)


def _clean_text_to_chapters(raw: str, default_title: str) -> list[dict]:
    raw_lines = raw.replace("\r\n", "\n").replace("\r", "\n").split("\n")

    # Pass 1: Detect repeated running page headers / footers (e.g. book title / author repeated on every page)
    title_key = _norm_header_key(default_title)
    short_counts: Counter[str] = Counter()
    for ln in raw_lines:
        s = ln.strip()
        if not s or len(s) > 88 or s.startswith(("—", "–", "-", "«", '"')):
            continue
        if _CHAPTER_RE.match(s):
            continue
        key = _norm_header_key(s)
        if len(key) >= 3:
            short_counts[key] += 1

    repeated_headers = {k for k, c in short_counts.items() if c >= 3}
    if len(title_key) >= 4:
        repeated_headers.add(title_key)

    chapters: list[dict] = []
    cur_title = "Capítulo 1"
    cur_buf: list[str] = []
    cur_paras: list[str] = []
    seen_title_once = False

    def _flush_para():
        if not cur_buf:
            return
        text = " ".join(x.strip() for x in cur_buf if x.strip()).strip()
        text = _INLINE_FN_RE.sub("", text)
        text = re.sub(r"\s{2,}", " ", text).strip()
        cur_buf.clear()
        if len(text) < 4:
            return
        if _BOILERPLATE_RE.search(text) or _FOOTNOTE_PARA_RE.match(text):
            return
        cur_paras.append(text)

    def _flush_chapter():
        _flush_para()
        if cur_paras:
            chapters.append({"title": cur_title, "paragraphs": list(cur_paras)})
            cur_paras.clear()

    for ln in raw_lines:
        s = ln.strip()
        if not s:
            _flush_para()
            continue
        if _PAGE_NUM_RE.match(s) or _BOILERPLATE_RE.search(s) or _FOOTNOTE_PARA_RE.match(s):
            _flush_para()
            continue
        if len(s) <= 88 and not s.startswith(("—", "–", "-", "«", '"')) and not _CHAPTER_RE.match(s):
            hkey = _norm_header_key(s)
            if hkey in repeated_headers:
                if hkey == title_key and not seen_title_once:
                    seen_title_once = True
                _flush_para()
                continue
        if len(s) <= 85 and _CHAPTER_RE.match(s):
            _flush_chapter()
            cur_title = s
            continue
        cur_buf.append(s)
    _flush_chapter()

    if not chapters:
        return [{"title": default_title, "paragraphs": ["No se encontró texto legible en este archivo."]}]

    if len(chapters) == 1 and len(chapters[0]["paragraphs"]) > 55:
        all_p = chapters[0]["paragraphs"]
        return [
            {"title": f"Parte {(idx // 35) + 1}", "paragraphs": all_p[idx : idx + 35]}
            for idx in range(0, len(all_p), 35)
        ]
    return chapters


def _strip_soup_noise(soup: BeautifulSoup) -> None:
    """Remove scripts, styles, headers, footers, EPUB footnote asides & superscript ref markers."""
    for tag in soup(["script", "style", "head", "header", "footer", "nav", "aside"]):
        tag.decompose()
    for el in soup.find_all(attrs={"epub:type": re.compile(r"footnote|endnote|pagebreak|header|footer", re.I)}):
        el.decompose()
    for el in soup.find_all(class_=re.compile(r"footnote|endnote|nota|notas|header|footer|running|pagenum|calibre_pb", re.I)):
        el.decompose()
    for sup in soup.find_all("sup"):
        stxt = sup.get_text(strip=True)
        if re.fullmatch(r"[\[\(]?\d{1,3}[\]\)]?|[*†‡]+", stxt):
            sup.decompose()


def parse_book_file(path_str: str) -> dict:
    """Parse PDF, EPUB (.xml/.xhtml/.html), TXT or MD with header & footnote filtering."""
    p = Path(path_str).expanduser().resolve()
    title = p.stem.replace("_", " ").replace("-", " ").strip().title() or "Libro sin título"
    ext = p.suffix.lower()
    raw = ""

    if ext == ".pdf":
        pdftotext = shutil.which("pdftotext")
        if pdftotext:
            proc = subprocess.run([pdftotext, str(p), "-"], capture_output=True, text=True, timeout=30)
            if proc.returncode == 0:
                raw = proc.stdout
    elif ext == ".epub":
        parts = []
        with zipfile.ZipFile(p, "r") as zf:
            names = zf.namelist()
            content_names = []
            opf = next((n for n in names if n.lower().endswith(".opf")), None)
            if opf:
                try:
                    opf_soup = BeautifulSoup(zf.read(opf).decode("utf-8", errors="ignore"), "html.parser")
                    manifest = {
                        item.get("id"): item.get("href")
                        for item in opf_soup.find_all("item")
                        if item.get("id") and item.get("href")
                    }
                    base_dir = str(Path(opf).parent).strip(".")
                    for ref in opf_soup.find_all("itemref"):
                        href = manifest.get(ref.get("idref"))
                        if not href:
                            continue
                        cand = f"{base_dir}/{href}".lstrip("/") if base_dir else href
                        if cand in names and not any(k in cand.lower() for k in ("portada", "cover", "nav", "toc", "notas", "footnote")):
                            content_names.append(cand)
                except Exception:
                    content_names = []
            if not content_names:
                content_names = sorted(
                    n for n in names
                    if n.lower().endswith((".xhtml", ".html", ".htm", ".xml"))
                    and not n.lower().startswith("meta-inf/")
                    and not any(k in n.lower() for k in ("nav", "toc", "portada", "cover", "container.xml", "notas", "footnote"))
                )
            for name in content_names:
                try:
                    soup = BeautifulSoup(zf.read(name).decode("utf-8", errors="ignore"), "html.parser")
                    _strip_soup_noise(soup)
                    txt = soup.get_text("\n")
                    if len(txt.strip()) >= 30:
                        parts.append(txt)
                except Exception:
                    continue
        raw = "\n\n".join(parts)
    else:
        raw = p.read_text(encoding="utf-8", errors="ignore")

    chapters = _clean_text_to_chapters(raw, title)
    return {
        "id": f"file:{p.name}:{p.stat().st_size if p.is_file() else 0}",
        "title": title,
        "author": "Biblioteca Personal",
        "path": str(p),
        "chapters": chapters,
    }


def build_showcase_book() -> dict:
    """Rich built-in dramatized sample book so LeoraAudiobooks shines immediately on first launch."""
    return {
        "id": "builtin:puerta-de-las-flores",
        "title": "El Guardián de la Puerta de las Flores",
        "author": "LeoraOS Originals · Edición Dramatizada",
        "path": "",
        "chapters": [
            {
                "title": "Capítulo 1 · Lluvia sobre la Biblioteca",
                "paragraphs": [
                    "La lluvia golpeaba con suavidad los altos ventanales de la vieja biblioteca mientras el fuego de la chimenea iluminaba los lomos dorados.",
                    "—¿Escuchaste ese sonido en el corredor? —preguntó Elena, acercando la lámpara de aceite hacia el mapa antiguo.",
                    "—No es el viento —respondió Mateo con voz serena—. Cada noche, cuando el reloj marca las doce, los libros comienzan a recordar a quienes los escribieron.",
                    "Afuera, un trueno lejano recorrió los tejados de piedra y el perfume de la madera húmeda llenó la sala.",
                    "—Entonces abramos la primera página —dijo Elena sonriendo—. Esta historia merece ser escuchada.",
                ],
            },
            {
                "title": "Capítulo 2 · El Mapa de las Estrellas",
                "paragraphs": [
                    "Sobre la mesa de roble se desplegó una carta náutica trazada en tinta azul y polvo de oro.",
                    "—Esta ruta cruza desde el Mediterráneo hasta los páramos de los Andes —explicó el maestro Tomás señalando la brújula.",
                    "—Nadie ha recorrido ese camino desde hace un siglo —susurró Sofía maravillada—. ¿De verdad sigue en pie el puente de cristal?",
                    "El viento de la madrugada sopló entre las columnas del claustro mientras las campanas anunciaban el amanecer.",
                ],
            },
        ],
    }
