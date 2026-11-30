#!/usr/bin/env python3
"""Vygeneruje logo a grafiku PolarisOS (SVG + PNG).

Vše je nakreslené křivkami; font je potřeba jen při generování (text se
převádí na cesty). Spuštění viz README.md.
"""
import math
import pathlib
import subprocess

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

CREDIT = "Built with <3 by Nieuport Labs"
ACCENT, ACCENT_LIGHT = "#4f8cff", "#a6e4ff"
NIGHT, INK, PAPER = "#0a0d16", "#f3f5fa", "#12151d"
FONT = "/usr/share/fonts/noto/NotoSans-Medium.ttf"

OUT = pathlib.Path(__file__).resolve().parent / "out"

_font = TTFont(FONT)
_glyphs = _font.getGlyphSet()
_cmap = _font.getBestCmap()
_upem = _font["head"].unitsPerEm


def text(s, size, x, y, fill, anchor="start", opacity=1.0, tracking=0.0):
    """Text jako SVG cesty; (x, y) je účaří."""
    pen_x, parts = 0.0, []
    for ch in s:
        glyph = _glyphs[_cmap[ord(ch)]]
        pen = SVGPathPen(_glyphs)
        glyph.draw(pen)
        parts.append(f'<path transform="translate({pen_x:.1f} 0)" d="{pen.getCommands()}"/>')
        pen_x += glyph.width + tracking * _upem
    k = size / _upem
    width = pen_x * k
    x -= {"start": 0, "middle": width / 2, "end": width}[anchor]
    return (f'<g fill="{fill}" opacity="{opacity}" '
            f'transform="translate({x:.2f} {y:.2f}) scale({k:.5f} {-k:.5f})">{"".join(parts)}</g>')


DEFS = (f'<linearGradient id="star" x1="0" y1="0" x2="0.6" y2="1">'
        f'<stop stop-color="{ACCENT_LIGHT}"/><stop offset="1" stop-color="{ACCENT}"/></linearGradient>'
        '<linearGradient id="tile" x1="0" y1="0" x2="1" y2="1">'
        '<stop stop-color="#1c2b52"/><stop offset="1" stop-color="#0a0d16"/></linearGradient>')


def star(cx, cy, up, side, pinch=0.13, fill="url(#star)"):
    """Čtyřcípá hvězda (Polárka) s prohnutými hranami."""
    a, b = up * pinch, side * pinch
    pts = [(cx, cy - up), (cx + side, cy), (cx, cy + up), (cx - side, cy)]
    ctrl = [(cx + b, cy - a), (cx + b, cy + a), (cx - b, cy + a), (cx - b, cy - a)]
    d = f"M{pts[0][0]:.2f} {pts[0][1]:.2f}"
    for i in range(4):
        end = pts[(i + 1) % 4]
        d += f"Q{ctrl[i][0]:.2f} {ctrl[i][1]:.2f} {end[0]:.2f} {end[1]:.2f}"
    return f'<path d="{d}Z" fill="{fill}"/>'


def mark(background=True):
    """Znak 512×512: rohy obrazu stažené dovnitř (ořez okrajů) a Polárka."""
    s = ""
    if background:
        s += '<rect width="512" height="512" rx="116" fill="url(#tile)"/>'
    corners = ("M96 188V152Q96 128 120 128H168", "M344 128H392Q416 128 416 152V188",
               "M416 324V360Q416 384 392 384H344", "M168 384H120Q96 384 96 360V324")
    s += (f'<g fill="none" stroke="{ACCENT}" stroke-width="22" stroke-linecap="round">'
          + "".join(f'<path d="{d}"/>' for d in corners) + "</g>")
    return s + star(256, 256, 176, 108)


def wordmark(ink, accent=ACCENT):
    """Nápis „polarisOS“. Výška x = 100, účaří y = 100; vrací (svg, šířka)."""
    ring = '<circle cx="50" cy="50" r="43"/>'
    letters = [
        (ring + '<path d="M7 50V148"/>', 100),                      # p
        (ring, 100),                                                # o
        ('<path d="M7-36V93"/>', 14),                               # l
        (ring + '<path d="M93 50V93"/>', 100),                      # a
        ('<path d="M7 93V7M7 50C7 25 26 7 56 8"/>', 62),            # r
        ('<path d="M7 7V93"/>', 14),                                # i (tečka = hvězda)
        ('<path d="M64 18C58 10 48 7 38 7C20 7 8 17 8 29C8 43 22 47 38 50'
         'C56 53.500 70 58 70 72C70 85 57 93 39 93C26 93 15 89 9 80"/>', 78),  # s
    ]
    x, body, dot = 0, "", ""
    for i, (shape, width) in enumerate(letters):
        body += f'<g transform="translate({x} 0)">{shape}</g>'
        if i == 5:
            dot = star(x + 7, -27, 25, 19, 0.16, accent)
        x += width + 22
    x += 8
    cap_s = "M77.3 -19.5C69.0 -31.5 55.2 -36.0 41.4 -36.0C16.6 -36.0 0.0 -21.0 0.0 -3.0C0.0 18.0 19.3 24.0 41.4 28.5C66.2 33.8 85.6 40.5 85.6 61.5C85.6 81.0 67.6 93.0 42.8 93.0C24.8 93.0 9.7 87.0 1.4 73.5"
    os_part = (f'<g transform="translate({x} 0)" stroke="{accent}">'
               f'<ellipse cx="58" cy="28.5" rx="53" ry="64.5"/>'
               f'<path transform="translate(138 0)" d="{cap_s}"/></g>')
    x += 232
    return (f'<g fill="none" stroke-width="14" stroke-linecap="round" stroke-linejoin="round">'
            f'<g stroke="{ink}">{body}</g>{os_part}</g>{dot}', x)


def svg(w, h, body, extra_defs=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
            f"<defs>{DEFS}{extra_defs}</defs>{body}</svg>\n")


def lockup(ink, x=0, y=0, scale=1.0):
    """Znak + nápis vedle sebe; přirozená velikost cca 1180×220."""
    word, width = wordmark(ink)
    body = (f'<g transform="scale({220 / 512})">{mark()}</g>'
            f'<g transform="translate(280 60)">{word}</g>')
    return f'<g transform="translate({x} {y}) scale({scale})">{body}</g>', (280 + width) * scale


def stars(w, h, count, seed):
    out = ""
    for _ in range(count):
        values = []
        for _ in range(4):
            seed = (seed * 48271) % 2147483647
            values.append(seed / 2147483647)
        fx, fy, fr, fo = values
        out += (f'<circle cx="{fx * w:.0f}" cy="{fy * fy * h * 0.75:.0f}" r="{1 + fr * 2.2:.1f}" '
                f'fill="#fff" opacity="{0.12 + fo * 0.5:.2f}"/>')
    return out


def ridges(w, h, colors):
    out = ""
    for layer, color in enumerate(colors):
        base = h * (0.70 + layer * 0.09)
        pts = [f"0,{h}"]
        for i in range(13):
            wave = math.sin(i * 1.7 + layer * 2.3) * 0.6 + math.sin(i * 0.9 + layer) * 0.4
            pts.append(f"{w * i / 12:.0f},{base - wave * h * (0.075 - layer * 0.016):.0f}")
        pts.append(f"{w},{h}")
        out += f'<polygon points="{" ".join(pts)}" fill="{color}"/>'
    return out


# název: (podklad, záře vpravo nahoře, záře vlevo dole, hřebeny)
THEMES = {
    "midnight": (NIGHT, "#2b4a86", "#3a2160", ("#10172b", "#0c1120", "#080b15")),
    "lagoon": ("#08110f", "#0f6a66", "#7a3b22", ("#0b1d1b", "#081513", "#050e0d")),
    "graphite": ("#0b0c0f", "#2a2e37", "#17191e", ("#101217", "#0c0d11", "#08090b")),
}


def wallpaper(name, credit=True, w=3840, h=2160, accent_star=True):
    base, top, low, ridge = THEMES[name]
    defs = "".join(
        f'<radialGradient id="{i}" cx="{cx}" cy="{cy}" r="{r}" gradientUnits="objectBoundingBox">'
        f'<stop stop-color="{c}"/><stop offset="1" stop-color="{c}" stop-opacity="0"/></radialGradient>'
        for i, cx, cy, r, c in (("g1", .84, .02, .62, top), ("g2", .02, 1, .6, low)))
    body = (f'<rect width="{w}" height="{h}" fill="{base}"/>'
            f'<rect width="{w}" height="{h}" fill="url(#g1)"/><rect width="{w}" height="{h}" fill="url(#g2)"/>'
            + stars(w, h, 150, 1234 + len(name))
            + (star(w * .78, h * .24, w * .022, w * .014) if accent_star else "") + ridges(w, h, ridge))
    if credit:  # 5 % od okraje, aby ho neusekla televize
        body += text(CREDIT, 34, w * .95, h * .95, INK, "end", 0.42, 0.01)
    return svg(w, h, body, defs)


def centred(w, h, scale, base_y, tagline=None, credit_y=None, credit_size=26):
    """Lockup uprostřed s volitelným podtitulem a poděkováním."""
    _, width = lockup(INK, scale=scale)
    body = lockup(INK, (w - width) / 2, base_y, scale)[0]
    if tagline:
        body += text(tagline, 40 * w / 1280, w / 2, base_y + 330 * scale, INK, "middle", 0.72)
    body += text(CREDIT, credit_size, w / 2, credit_y, INK, "middle", 0.5, 0.01)
    return body


def build():
    OUT.mkdir(exist_ok=True)
    files = {
        "icon.svg": (svg(512, 512, mark()), (512, 256, 128, 48)),
        "mark.svg": (svg(512, 512, mark(background=False)), ()),
    }
    for name, ink in (("logo-dark", INK), ("logo-light", PAPER)):
        _, width = lockup(ink)
        files[f"{name}.svg"] = (svg(math.ceil(width) + 12, 222, lockup(ink)[0]), (1200,))
    for theme in THEMES:
        files[f"wallpaper-{theme}.svg"] = (wallpaper(theme), (3840,))

    bg = '<rect width="{w}" height="{h}" fill="' + NIGHT + '"/>'
    files["boot-splash.svg"] = (svg(1920, 1080, bg.format(w=1920, h=1080)
                                    + centred(1920, 1080, .62, 420, credit_y=720)), (1920,))
    banner_bg = wallpaper("midnight", credit=False, w=1280, h=640, accent_star=False)
    inner = banner_bg.split("</defs>", 1)[1].rsplit("</svg>", 1)[0]
    defs = banner_bg.split("<defs>", 1)[1].split("</defs>", 1)[0][len(DEFS):]
    files["banner.svg"] = (svg(1280, 640, inner + centred(
        1280, 640, .66, 190, "A Linux TV OS for the living room", 560, 24), defs), (1280,))
    # vodoznak k vložení do rozhraní (průhledné pozadí)
    credit_svg = svg(520, 44, text(CREDIT, 30, 260, 32, INK, "middle", 0.6, 0.01))
    files["credit.svg"] = (credit_svg, ())

    for name, (content, widths) in files.items():
        path = OUT / name
        path.write_text(content, encoding="utf-8", newline="\n")
        for width in widths:
            suffix = f"-{width}" if len(widths) > 1 else ""
            png = OUT / f"{path.stem}{suffix}.png"
            subprocess.run(["rsvg-convert", "-w", str(width), "-o", str(png), str(path)], check=True)


if __name__ == "__main__":
    build()
