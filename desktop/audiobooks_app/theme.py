"""Live LeoraOS 1 Flowers Gate Liquid Glass QSS Theme for LeoraAudiobooks."""
from __future__ import annotations

from macos_ui import apply_kde_blur, palette, read_appearance_full, sync_qt_palette


def apply_audiobooks_theme(win, paper_theme: str = "night") -> dict:
    dark, op, opaque, accent = read_appearance_full()
    pal = palette(dark, op, opaque, accent)
    is_max = bool(win.isMaximized() or win.isFullScreen())
    rad = 0 if is_max else 16
    inner_rad = 0 if is_max else 15
    amber = "#F59E0B" if dark else "#D97706"

    if paper_theme == "sepia":
        page_bg, page_fg, page_hi = "#F4ECD8", "#2B2118", "rgba(217, 119, 6, 0.22)"
    elif paper_theme == "day":
        page_bg, page_fg, page_hi = "#FFFFFF", "#18181B", "rgba(10, 132, 255, 0.16)"
    else:
        page_bg, page_fg, page_hi = "#0B0D14", "#F4F6FA", "rgba(245, 158, 11, 0.24)"

    win.shell.setStyleSheet(f"""
        QFrame#abShell {{
            background-color: {pal['win_bg']};
            border: {'none' if is_max else f"1px solid {pal['border_strong']}"};
            border-radius: {rad}px;
        }}
        QFrame#abSidebar {{
            background-color: {pal['side_bg']};
            border-right: 1px solid {pal['divider']};
            border-top-left-radius: {inner_rad}px;
            border-bottom-left-radius: {inner_rad}px;
        }}
        QFrame#abTopBar {{
            background-color: {pal['bar_bg']};
            border-top-right-radius: {inner_rad}px;
            border-bottom: 1px solid {pal['divider']};
        }}
        QFrame#abDock {{
            background-color: {pal['bar_bg']};
            border-top: 1px solid {pal['divider']};
            border-bottom-right-radius: {inner_rad}px;
        }}
        QLabel {{ color: {pal['text']}; background: transparent; }}
        QLabel#abBrand {{ font-size: 15px; font-weight: 800; letter-spacing: -0.3px; }}
        QLabel#abSecLbl {{ color: {pal['muted']}; font-size: 10px; font-weight: 800; letter-spacing: 1.1px; padding-top: 8px; }}
        QLabel#abMoodPill {{
            background: rgba(245, 158, 11, 0.18);
            color: {amber};
            border: 1px solid rgba(245, 158, 11, 0.42);
            border-radius: 12px;
            padding: 4px 11px;
            font-size: 11.5px;
            font-weight: 700;
        }}
        QListWidget {{
            background: {pal['card_bg']};
            color: {pal['text']};
            border: 1px solid {pal['border']};
            border-radius: 12px;
            padding: 4px;
            outline: none;
            font-size: 12px;
        }}
        QListWidget::item {{ padding: 7px 9px; border-radius: 8px; }}
        QListWidget::item:selected {{ background: {amber}; color: #0B0D12; font-weight: 700; }}
        QPushButton[class="abBtn"] {{
            background: {pal['card_bg']};
            color: {pal['text']};
            border: 1px solid {pal['border']};
            border-radius: 11px;
            padding: 6px 12px;
            font-size: 12px;
            font-weight: 700;
        }}
        QPushButton[class="abBtn"]:hover {{ background: {pal['hover_bg']}; }}
        QPushButton[class="abPrimary"] {{
            background: {amber};
            color: #0B0D12;
            border: none;
            border-radius: 14px;
            padding: 8px 18px;
            font-size: 13px;
            font-weight: 800;
        }}
        QComboBox {{
            background: {pal['input_bg']};
            color: {pal['text']};
            border: 1px solid {pal['border']};
            border-radius: 10px;
            padding: 4px 9px;
            font-size: 12px;
        }}
        QTextBrowser#abReader {{
            background-color: {page_bg};
            color: {page_fg};
            border: 1px solid {pal['border']};
            border-radius: 16px;
            padding: 24px 32px;
            font-size: 16px;
        }}
    """)
    sync_qt_palette(win, pal)
    apply_kde_blur(win)
    return {"page_bg": page_bg, "page_fg": page_fg, "page_hi": page_hi, "dark": dark}
