"""Lucide icons from the supplied HTML design, rendered locally by Qt."""
from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

# Lucide v0.468.0 (ISC), https://lucide.dev/license
ICONS = {
    'flame': '<path d="M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.38-.5-2-1-3-1.072-2.143-.224-4.054 2-6 .5 2.5 2 4.9 4 6.5 2 1.6 3 3.5 3 5.5a7 7 0 1 1-14 0c0-1.153.433-2.294 1-3a2.5 2.5 0 0 0 2.5 2.5z"/>',
    'sliders-horizontal': '<path d="M3 4h7m4 0h7M3 12h5m4 0h9M3 20h9m4 0h5M14 2v4M8 10v4m8 4v4"/>',
    'history': '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8M3 3v5h5M12 7v5l4 2"/>',
    'settings': (
        '<path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.38a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"/>'
        '<circle cx="12" cy="12" r="3"/>'
    ),
    'plus': '<path d="M5 12h14M12 5v14"/>',
    'clock': '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
    'shuffle': '<path d="m18 14 4 4-4 4m0-20 4 4-4 4M2 18h1.973a4 4 0 0 0 3.3-1.7l5.454-8.6a4 4 0 0 1 3.3-1.7H22M2 6h1.972a4 4 0 0 1 3.6 2.2M22 18h-6.041a4 4 0 0 1-3.3-1.8l-.359-.45"/>',
    'message-square': '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
    'rotate-ccw': '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8M3 3v5h5"/>',
    'trash-2': '<path d="M3 6h18M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2M10 11v6m4-6v6"/>',
}

# Filled flame and tile from the prototype's title bar.
TILE = """<defs><linearGradient id="ember" x2="1" y2="1">
<stop stop-color="#FF5722"/><stop offset="1" stop-color="#FF6B35"/>
</linearGradient></defs><rect width="24" height="24" rx="6" fill="url(#ember)" stroke="none"/>
<g transform="translate(3.6 3.6) scale(.7)" fill="white" stroke="none">
<path d="M12.9 2.6c.4-.4 1.1-.1 1.1.5 0 2.5 1.4 4.1 2.9 5.7 1.6 1.7 3.1 3.4 3.1 6.4 0 4.3-3.5 7.8-8 7.8s-8-3.5-8-7.8c0-2.5 1.2-4.8 3-6.3.4-.3 1-.1 1 .4.1 1.1.6 2 1.3 2.5-.4-3.1 1.1-6.6 3.6-9.2z"/>
</g>"""


@lru_cache(maxsize=48)
def icon_pixmap(name, size, color='#FF5722', fill='none', fill_opacity=1):
    contents = TILE if name == 'app' else ICONS[name]
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"
        fill="{fill}" fill-opacity="{fill_opacity}" stroke="{color}" stroke-width="2" stroke-linecap="round"
        stroke-linejoin="round">{contents}</svg>'''
    renderer = QSvgRenderer(QByteArray(svg.encode('utf-8')))
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return pixmap


def design_icon(name, size=18, color='#FF5722', fill='none', fill_opacity=1):
    return QIcon(icon_pixmap(name, size, color, fill, fill_opacity))
