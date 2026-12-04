"""True vector SVG icons and Argus brand mark rendered via QtSvg."""

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QIconEngine, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtSvgWidgets import QSvgWidget

ARGUS_SHIELD_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 36 36">
  <defs>
    <linearGradient id="shieldGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#2563eb"/>
      <stop offset="100%" stop-color="#0ea5e9"/>
    </linearGradient>
  </defs>
  <path d="M18 2.2 L31.7 7.2 C31.7 20.2 25.9 28.8 18 33.8 C10.1 28.8 4.3 20.2 4.3 7.2 Z"
        fill="url(#shieldGrad)" stroke="#93c5fd" stroke-width="1.3" stroke-linejoin="round"/>
  <path d="M7.2 17 C12.2 8.2, 23.8 8.2, 28.8 17 C23.8 25.8, 12.2 25.8, 7.2 17 Z"
        fill="#121214" stroke="#e0f2fe" stroke-width="1.3" stroke-linejoin="round"/>
  <circle cx="18" cy="17" r="4.8" fill="#38bdf8"/>
  <circle cx="18" cy="17" r="2.2" fill="#121214"/>
  <circle cx="19.5" cy="15.5" r="1.1" fill="#fafafa"/>
</svg>"""

SUN_SVG_TEMPLATE = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"
     stroke="{color}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
  <circle cx="12" cy="12" r="4"/>
  <path d="M12 2v2"/>
  <path d="M12 20v2"/>
  <path d="m4.93 4.93 1.41 1.41"/>
  <path d="m17.66 17.66 1.41 1.41"/>
  <path d="M2 12h2"/>
  <path d="M20 12h2"/>
  <path d="m6.34 17.66-1.41 1.41"/>
  <path d="m19.07 4.93-1.41 1.41"/>
</svg>"""

MOON_SVG_TEMPLATE = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"
     stroke="{color}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
  <path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>
</svg>"""

PLUS_SVG_TEMPLATE = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"
     stroke="{color}" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round">
  <path d="M12 4.5v15"/>
  <path d="M4.5 12h15"/>
</svg>"""

UPDATE_SVG_TEMPLATE = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"
     stroke="{color}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">
  <path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/>
  <path d="M3 3v5h5"/>
  <path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16"/>
  <path d="M16 16h5v5"/>
</svg>"""

CHECK_SVG_TEMPLATE = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"
     stroke="{color}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">
  <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>
  <path d="m9 12 2 2 4-4"/>
</svg>"""

FOLDER_SVG_TEMPLATE = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"
     stroke="{color}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
  <path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/>
</svg>"""

SYSTEM_SVG_TEMPLATE = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"
     stroke="{color}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
  <rect x="2" y="3" width="20" height="14" rx="2"/>
  <path d="M8 21h8"/>
  <path d="M12 17v4"/>
</svg>"""


class SvgIconEngine(QIconEngine):
    """QIconEngine that renders inline SVG directly onto the target paint device."""

    def __init__(self, svg_text, align_left=False):
        super().__init__()
        self._svg_text = svg_text
        self._align_left = align_left
        self._renderer = QSvgRenderer(QByteArray(svg_text.encode("utf-8")))

    def paint(self, painter, rect, mode, state):
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        side = min(rect.width(), rect.height())
        x = rect.x() if self._align_left else rect.x() + (rect.width() - side) / 2.0
        y = rect.y() + (rect.height() - side) / 2.0
        self._renderer.render(painter, QRectF(x, y, side, side))
        painter.restore()

    def pixmap(self, size, mode, state):
        pixmap = QPixmap(size)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        self.paint(painter, pixmap.rect(), mode, state)
        painter.end()
        return pixmap

    def clone(self):
        return SvgIconEngine(self._svg_text, align_left=self._align_left)


def create_argus_pixmap(size=36):
    """Render the Argus shield-and-eye SVG emblem into a crisp QPixmap."""
    dpr = 2
    pixmap = QPixmap(size * dpr, size * dpr)
    pixmap.setDevicePixelRatio(dpr)
    pixmap.fill(Qt.transparent)
    renderer = QSvgRenderer(QByteArray(ARGUS_SHIELD_SVG.encode("utf-8")))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return pixmap


def create_argus_logo_widget(size=36, parent=None):
    """Return a live vector QSvgWidget displaying the Argus shield-and-eye emblem."""
    widget = QSvgWidget(parent)
    widget.load(QByteArray(ARGUS_SHIELD_SVG.encode("utf-8")))
    widget.setFixedSize(size, size)
    widget.setStyleSheet("background: transparent;")
    return widget


def create_argus_icon():
    """Return a vector QIcon containing the Argus shield emblem."""
    return QIcon(SvgIconEngine(ARGUS_SHIELD_SVG))


def create_sun_icon(color="#e2e8f0", size=20, align_left=False):
    """Return a vector hollow sun outline QIcon for light mode."""
    del size  # SVG renders at any requested target size dynamically
    return QIcon(SvgIconEngine(SUN_SVG_TEMPLATE.format(color=color), align_left=align_left))


def create_moon_icon(color="#0f172a", size=20, align_left=False):
    """Return a vector hollow crescent moon outline QIcon for dark mode."""
    del size  # SVG renders at any requested target size dynamically
    return QIcon(SvgIconEngine(MOON_SVG_TEMPLATE.format(color=color), align_left=align_left))


def create_plus_icon(color="#ffffff"):
    """Return a bold vector plus symbol QIcon with trailing horizontal breathing room."""
    return QIcon(SvgIconEngine(PLUS_SVG_TEMPLATE.format(color=color), align_left=True))


def create_update_icon(color="#0f172a"):
    """Return a vector refresh/update QIcon with trailing horizontal breathing room."""
    return QIcon(SvgIconEngine(UPDATE_SVG_TEMPLATE.format(color=color), align_left=True))


def create_check_icon(color="#ffffff"):
    """Return a vector shield-check QIcon with trailing horizontal breathing room."""
    return QIcon(SvgIconEngine(CHECK_SVG_TEMPLATE.format(color=color), align_left=True))


def create_folder_icon(color="#e2e8f0"):
    """Return a centered vector folder-browse QIcon."""
    return QIcon(SvgIconEngine(FOLDER_SVG_TEMPLATE.format(color=color)))


def create_system_icon(color="#e2e8f0", size=20, align_left=False):
    """Return a vector hollow monitor outline QIcon for system default theme."""
    del size  # SVG renders at any requested target size dynamically
    return QIcon(SvgIconEngine(SYSTEM_SVG_TEMPLATE.format(color=color), align_left=align_left))
