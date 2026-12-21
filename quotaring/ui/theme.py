"""Light and dark palettes (the QML popup and settings window colour themselves from these)."""

from __future__ import annotations

import os
from dataclasses import dataclass, replace

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication


@dataclass(frozen=True)
class Palette:
    name: str
    bg: str
    card: str
    border: str
    text: str
    muted: str
    track: str
    accent: str
    ok: str
    warn: str
    bad: str
    info: str
    surface: str = "#232730"
    subtle: str = "#252932"


LIGHT = Palette(
    "light",
    bg="#f4f3ef",
    card="#ffffff",
    border="#e2dfd8",
    text="#1a1917",
    muted="#6c6961",
    track="#eae7e0",
    accent="#3f5468",
    ok="#2f8f5b",
    warn="#c98a12",
    bad="#cf4b3f",
    info="#6c6961",
    surface="#f0eee9",
    subtle="#eceae4",
)
DARK = Palette(
    "dark",
    bg="#14161a",
    card="#1c1f25",
    border="#2c3039",
    text="#f1f0ec",
    muted="#9296a1",
    track="#292d36",
    accent="#a9b8c8",
    ok="#5cc28a",
    warn="#e0b04a",
    bad="#ef6f62",
    info="#9296a1",
    surface="#232730",
    subtle="#252932",
)

# Accent colours (the logo's colour too; Settings > Accent colour): light theme, dark theme.
ACCENTS = {
    "slate": ("#3f5468", "#a9b8c8"),
    "ink": ("#1d1c1a", "#ecebe8"),
    "amber": ("#a15f00", "#f2b544"),
}
DEFAULT_ACCENT = "slate"
# Amber would match the "limit near" colour, so the warning moves to orange with it.
WARN_WITH_AMBER = ("#c2581a", "#f0874a")


def with_accent(p: Palette, accent: str) -> Palette:
    light, dark = ACCENTS.get(accent, ACCENTS[DEFAULT_ACCENT])
    is_dark = p.name == "dark"
    p = replace(p, accent=dark if is_dark else light)
    if accent == "amber":
        p = replace(p, warn=WARN_WITH_AMBER[1] if is_dark else WARN_WITH_AMBER[0])
    return p


def system_is_dark() -> bool:
    hints = QGuiApplication.styleHints()
    scheme = getattr(hints, "colorScheme", None)
    if scheme is not None:
        s = scheme()
        if s == Qt.ColorScheme.Dark:
            return True
        if s == Qt.ColorScheme.Light:
            return False
    return QGuiApplication.palette().window().color().lightness() < 128


def panel_is_dark() -> bool:
    """Whether the panel holding the tray icon is dark, which is what the icon is drawn against."""
    if "GNOME" in os.environ.get("XDG_CURRENT_DESKTOP", ""):
        return True  # GNOME's top bar stays dark in the light theme too
    return system_is_dark()


def resolve(theme: str, accent: str = DEFAULT_ACCENT) -> Palette:
    if theme == "dark":
        base = DARK
    elif theme == "light":
        base = LIGHT
    else:
        base = DARK if system_is_dark() else LIGHT
    return with_accent(base, accent)
