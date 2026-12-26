import ctypes
import os
import sys

import customtkinter as ctk
from PIL import Image

# --- Bold High-Contrast Light Palette ---
BG = "#DCE1F0"
CARD = "#FFFFFF"
HERO_BG = "#231F52"
HERO_HOVER = "#2E2968"
HEADER_ACCENT_BG = "#4F46E5"
OUTPUT_HEADER_BG = "#EEF1F8"

SURFACE = "#F8FAFC"
SURFACE_HOVER = "#EEF2FF"
EMPTY_BOX_BG = "#F6F8FF"

BORDER = "#C8D0E4"
INPUT_BORDER = "#CBD5E1"
DIVIDER = "#DCE2F0"

TEXT = "#0F172A"
TEXT_MUTED = "#64748B"

ACCENT = "#4F46E5"
ACCENT_HOVER = "#4338CA"

FETCH_BG = "#F5B81D"
FETCH_HOVER = "#E0A30C"
FETCH_TEXT = "#1E1B4B"

PROGRESS_FILL = "#4F46E5"
PROGRESS_TRACK = "#DCE2F0"

SUCCESS = "#16A34A"
WARNING = "#D97706"
DANGER = "#E11D48"

# --- Solid Top Stat Badges ---
BADGE_SELECTED_BG = "#475569"
BADGE_SELECTED_FG = "#FFFFFF"

BADGE_GRABBED_BG = "#0D8A4E"
BADGE_GRABBED_FG = "#FFFFFF"

BADGE_FAILED_BG = "#C81E3A"
BADGE_FAILED_FG = "#FFFFFF"

# --- Soft Per-Row Status Badges ---
BADGE_MUTED_BG = "#F1F5F9"
BADGE_MUTED_FG = "#64748B"

BADGE_INFO_BG = "#E0E7FF"
BADGE_INFO_FG = "#4338CA"

BADGE_SUCCESS_BG = "#DCFCE7"
BADGE_SUCCESS_FG = "#15803D"

BADGE_WARNING_BG = "#FEF3C7"
BADGE_WARNING_FG = "#B45309"

BADGE_DANGER_BG = "#FEE2E2"
BADGE_DANGER_FG = "#DC2626"

# --- Disabled & Hover States ---
DISABLED_BG = "#F1F5F9"
DISABLED_BORDER = "#DCE2EC"
DISABLED_TEXT = "#94A3B8"

DISABLED_HERO_BG = "#35306B"
DISABLED_HERO_BORDER = "#464085"
DISABLED_HERO_TEXT = "#9490C4"

SCROLLBAR_FG = "#94A3B8"
SCROLLBAR_HOVER = "#64748B"

STATUS_BADGE_STYLES = {
    "Pending": (BADGE_MUTED_BG, BADGE_MUTED_FG),
    "Grabbing": (BADGE_INFO_BG, BADGE_INFO_FG),
    "Done": (BADGE_SUCCESS_BG, BADGE_SUCCESS_FG),
    "Failed": (BADGE_DANGER_BG, BADGE_DANGER_FG),
}

# --- Typography ---
FONT_FAMILY = "Segoe UI"
FONT_MONO = "Consolas"

FONT_TITLE = (FONT_FAMILY, 18, "bold")
FONT_HEADING = (FONT_FAMILY, 13, "bold")
FONT_BODY = (FONT_FAMILY, 13)
FONT_BODY_BOLD = (FONT_FAMILY, 13, "bold")
FONT_CAPTION = (FONT_FAMILY, 11)
FONT_BADGE = (FONT_FAMILY, 11, "bold")
FONT_MONO_BODY = (FONT_MONO, 12)

# --- 8px Spacing Grid & Radii ---
SPACE_XS = 4
SPACE_SM = 8
SPACE_MD = 16
SPACE_LG = 24

RADIUS_CARD = 12
RADIUS_CONTROL = 8
RADIUS_BADGE = 8

BTN_HEIGHT = 40
INPUT_HEIGHT = 40

_ICON_CACHE: dict[tuple[str, str, tuple[int, int]], ctk.CTkImage] = {}


def enable_dpi_awareness() -> None:
    """Keep text and icons crisp under Windows display scaling."""
    if os.name != "nt":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def resource_path(relative_path: str) -> str:
    """Resolve asset paths for both source execution (src/) and PyInstaller --onefile."""
    if hasattr(sys, "_MEIPASS"):
        base = sys._MEIPASS
    else:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, relative_path)


def _hex_to_rgb(color_hex: str) -> tuple[int, int, int]:
    h = color_hex.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def load_icon(
    name: str,
    color_hex: str = TEXT,
    size: tuple[int, int] = (16, 16),
) -> ctk.CTkImage | None:
    """Load a local PNG line icon from assets/icons and tint it cleanly."""
    key = (name, color_hex.lower(), size)
    cached = _ICON_CACHE.get(key)
    if cached is not None:
        return cached

    path = resource_path(os.path.join("assets", "icons", f"{name}.png"))
    if not os.path.isfile(path):
        return None

    base = Image.open(path).convert("RGBA")
    r, g, b = _hex_to_rgb(color_hex)
    alpha = base.getchannel("A")
    tinted = Image.new("RGBA", base.size, (r, g, b, 255))
    tinted.putalpha(alpha)

    ctk_img = ctk.CTkImage(light_image=tinted, dark_image=tinted, size=size)
    _ICON_CACHE[key] = ctk_img
    return ctk_img


def style_button(
    btn: ctk.CTkButton,
    variant: str,
    enabled: bool,
    icon_name: str | None = None,
    icon_size: tuple[int, int] = (16, 16),
) -> None:
    """Apply consistent enabled/disabled styling so disabled buttons look clearly disabled."""
    state = "normal" if enabled else "disabled"

    if not enabled:
        if variant == "hero_gold":
            img = load_icon(icon_name, DISABLED_HERO_TEXT, icon_size) if icon_name else None
            btn.configure(
                state=state,
                fg_color=DISABLED_HERO_BG,
                hover_color=DISABLED_HERO_BG,
                border_width=1,
                border_color=DISABLED_HERO_BORDER,
                text_color=DISABLED_HERO_TEXT,
                text_color_disabled=DISABLED_HERO_TEXT,
                image=img,
            )
            return

        is_outline = variant.startswith("outline_")
        fg = SURFACE if is_outline else DISABLED_BG
        img = load_icon(icon_name, DISABLED_TEXT, icon_size) if icon_name else None
        btn.configure(
            state=state,
            fg_color=fg,
            hover_color=fg,
            border_width=1,
            border_color=DISABLED_BORDER,
            text_color=DISABLED_TEXT,
            text_color_disabled=DISABLED_TEXT,
            image=img,
        )
        return

    if variant == "hero_gold":
        img = load_icon(icon_name, FETCH_TEXT, icon_size) if icon_name else None
        btn.configure(
            state=state,
            fg_color=FETCH_BG,
            hover_color=FETCH_HOVER,
            border_width=0,
            border_color=FETCH_BG,
            text_color=FETCH_TEXT,
            text_color_disabled=DISABLED_HERO_TEXT,
            image=img,
        )
    elif variant == "primary":
        img = load_icon(icon_name, "#FFFFFF", icon_size) if icon_name else None
        btn.configure(
            state=state,
            fg_color=ACCENT,
            hover_color=ACCENT_HOVER,
            border_width=0,
            border_color=ACCENT,
            text_color="#FFFFFF",
            text_color_disabled=DISABLED_TEXT,
            image=img,
        )
    elif variant == "toolbar_soft":
        img = load_icon(icon_name, "#1E1B4B", icon_size) if icon_name else None
        btn.configure(
            state=state,
            fg_color="#EEF2FF",
            hover_color="#E0E7FF",
            border_width=1,
            border_color="#A5B4FC",
            text_color="#1E1B4B",
            text_color_disabled=DISABLED_TEXT,
            image=img,
        )
    elif variant == "secondary":
        img = load_icon(icon_name, TEXT, icon_size) if icon_name else None
        btn.configure(
            state=state,
            fg_color=CARD,
            hover_color="#F1F5F9",
            border_width=1,
            border_color=INPUT_BORDER,
            text_color=TEXT,
            text_color_disabled=DISABLED_TEXT,
            image=img,
        )
    elif variant == "outline_warning":
        img = load_icon(icon_name, "#92400E", icon_size) if icon_name else None
        btn.configure(
            state=state,
            fg_color="#FEF3C7",
            hover_color="#FDE68A",
            border_width=1,
            border_color="#D97706",
            text_color="#92400E",
            text_color_disabled=DISABLED_TEXT,
            image=img,
        )
    elif variant == "outline_danger":
        img = load_icon(icon_name, "#BE123C", icon_size) if icon_name else None
        btn.configure(
            state=state,
            fg_color="#FFF1F2",
            hover_color="#FFE4E6",
            border_width=1,
            border_color="#F43F5E",
            text_color="#BE123C",
            text_color_disabled=DISABLED_TEXT,
            image=img,
        )
