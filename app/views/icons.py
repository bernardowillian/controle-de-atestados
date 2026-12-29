"""Ícones desenhados localmente (sem arquivos nem serviços externos).

Traçados próprios sobre uma grade 24x24, renderizados com Pillow em resolução
quádrupla e reduzidos, para funcionar igual no Linux e no Windows empacotado.
"""
from __future__ import annotations

from PIL import Image, ImageDraw, ImageTk

from app.views.native_widgets import pixels

_SCALE = 4


def _l(*points):
    return ("line", points)


def _r(x0, y0, x1, y1):
    return ("line", ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)))


def _o(x0, y0, x1, y1):
    return ("oval", (x0, y0, x1, y1))


def _a(x0, y0, x1, y1, start, end):
    return ("arc", (x0, y0, x1, y1, start, end))


SHAPES = {
    "new": [_l((12, 4), (12, 20)), _l((4, 12), (20, 12))],
    "save": [_l((4, 4), (17, 4), (20, 7), (20, 20), (4, 20), (4, 4)), _r(8, 13, 16, 20),
             _l((8, 4), (8, 9), (15, 9), (15, 4))],
    "edit": [_l((4, 20), (5, 15), (16, 4), (20, 8), (9, 19), (4, 20)), _l((13, 7), (17, 11))],
    "refresh": [_a(4, 4, 20, 20, 40, 330), _l((20, 4), (20, 10), (14, 10))],
    "delete": [_l((4, 7), (20, 7)), _l((9, 7), (9, 4), (15, 4), (15, 7)),
               _l((6, 7), (7, 20), (17, 20), (18, 7)), _l((10, 11), (10, 16)), _l((14, 11), (14, 16))],
    "cancel": [_l((6, 6), (18, 18)), _l((18, 6), (6, 18))],
    "check": [_l((4, 13), (10, 19), (20, 6))],
    "search": [_o(4, 4, 16, 16), _l((14, 14), (20, 20))],
    "clear_filter": [_l((3, 5), (17, 5), (12, 12), (12, 18), (9, 20), (9, 12), (3, 5)),
                     _l((15, 15), (21, 21)), _l((21, 15), (15, 21))],
    "resume": [_l((9, 5), (4, 10), (9, 15)), _l((4, 10), (15, 10), (19, 12), (20, 16), (19, 20))],
    "expand": [_l((8, 5), (15, 12), (8, 19)), _l((19, 4), (19, 20))],
    "collapse": [_l((16, 5), (9, 12), (16, 19)), _l((5, 4), (5, 20))],
    "fullscreen": [_l((4, 9), (4, 4), (9, 4)), _l((15, 4), (20, 4), (20, 9)),
                   _l((20, 15), (20, 20), (15, 20)), _l((9, 20), (4, 20), (4, 15))],
    "logout": [_l((10, 4), (4, 4), (4, 20), (10, 20)), _l((9, 12), (20, 12)),
               _l((16, 8), (20, 12), (16, 16))],
    "users": [_o(5, 4, 13, 12), _a(2, 13, 16, 27, 180, 360), _o(15, 6, 20, 11),
              _a(13, 13, 22, 23, 250, 360)],
    "back": [_l((10, 6), (4, 12), (10, 18)), _l((4, 12), (20, 12))],
    "key": [_o(3, 8, 11, 16), _l((11, 12), (21, 12)), _l((17, 12), (17, 16)), _l((21, 12), (21, 16))],
    "import": [_l((12, 3), (12, 15)), _l((7, 10), (12, 15), (17, 10)),
               _l((4, 16), (4, 20), (20, 20), (20, 16))],
    "book": [_l((12, 6), (8, 4), (3, 5), (3, 19), (8, 18), (12, 20), (16, 18), (21, 19), (21, 5),
                (16, 4), (12, 6), (12, 20))],
    "warning": [_l((12, 3), (22, 20), (2, 20), (12, 3)), _l((12, 9), (12, 14)), _l((12, 17), (12, 17.5))],
    "info": [_o(3, 3, 21, 21), _l((12, 11), (12, 17)), _l((12, 7), (12, 7.5))],
    "overview": [_r(4, 4, 10, 10), _r(14, 4, 20, 10), _r(4, 14, 10, 20), _r(14, 14, 20, 20)],
    "employees": [_o(8, 3, 16, 11), _a(4, 13, 20, 29, 180, 360), _l((4, 21), (20, 21))],
    "units": [_l((4, 21), (4, 4), (14, 4), (14, 21)), _l((14, 9), (20, 9), (20, 21)),
              _l((3, 21), (21, 21)), _l((8, 8), (10, 8)), _l((8, 12), (10, 12)), _l((8, 16), (10, 16))],
    "roles": [_r(3, 8, 21, 20), _l((9, 8), (9, 4), (15, 4), (15, 8)), _l((3, 13), (21, 13))],
    "doctors": [_l((9, 3), (15, 3), (15, 9), (21, 9), (21, 15), (15, 15), (15, 21), (9, 21),
                   (9, 15), (3, 15), (3, 9), (9, 9), (9, 3))],
    "certificates": [_l((6, 3), (15, 3), (19, 7), (19, 21), (6, 21), (6, 3)),
                     _l((9, 10), (16, 10)), _l((9, 14), (16, 14)), _l((9, 18), (13, 18))],
    "cat": [_r(5, 5, 19, 21), _r(9, 3, 15, 7), _l((12, 10), (12, 15)), _l((12, 18), (12, 18.5))],
    "reports": [_l((3, 21), (21, 21)), _r(5, 12, 8, 21), _r(11, 4, 14, 21), _r(17, 9, 20, 21)],
    "backup": [_o(4, 3, 20, 9), _l((4, 6), (4, 18)), _l((20, 6), (20, 18)),
               _a(4, 9, 20, 15, 0, 180), _a(4, 15, 20, 21, 0, 180)],
    "calendar": [_r(4, 5, 20, 20), _l((4, 10), (20, 10)), _l((8, 3), (8, 7)), _l((16, 3), (16, 7))],
    "columns": [_r(3, 4, 21, 20), _l((9, 4), (9, 20)), _l((15, 4), (15, 20))],
    "attach": [_l((17, 8), (9, 16), (11, 18), (19, 10), (19, 6), (15, 4), (6, 13), (5, 17), (8, 20),
                  (12, 20), (20, 12))],
    "settings": [_l((4, 7), (20, 7)), _l((4, 17), (20, 17)), _o(7, 4, 13, 10), _o(12, 14, 18, 20)],
}


def render(name, color, size):
    """Imagem RGBA do ícone, em pixels físicos."""
    big = size * _SCALE
    unit = big / 24
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    width = max(1, round(2 * unit))
    for kind, data in SHAPES[name]:
        if kind == "line":
            points = [(x * unit, y * unit) for x, y in data]
            draw.line(points, fill=color, width=width, joint="curve")
            for x, y in (points[0], points[-1]):
                draw.ellipse((x - width / 2, y - width / 2, x + width / 2, y + width / 2), fill=color)
        elif kind == "oval":
            draw.ellipse([v * unit for v in data], outline=color, width=width)
        else:
            x0, y0, x1, y1, start, end = data
            draw.arc([x0 * unit, y0 * unit, x1 * unit, y1 * unit], start, end, fill=color, width=width)
    return image.resize((size, size), Image.LANCZOS)


def icon(master, name, color, size=18):
    """PhotoImage em cache por janela raiz; `size` é a medida lógica."""
    root = master._root()
    cache = getattr(root, "_sst_icons", None)
    if cache is None:
        cache = root._sst_icons = {}
    key = (name, color, size)
    if key not in cache:
        cache[key] = ImageTk.PhotoImage(render(name, color, pixels(master, size)), master=root)
    return cache[key]
