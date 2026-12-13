"""Draws WhoSaid's icons into frontend/public: the same mark as the top bar's logo (`Mark` in frontend/src/ui.jsx),
six rounded bars like a voice level, two per speaker colour.

  icons/favicon.svg        the browser tab: bars only, in the light theme's colours on a light tab strip and the
                           dark theme's on a dark one (prefers-color-scheme inside the SVG), sharp at any size
  icons/favicon-32.png     the same for browsers without SVG tab icons, on the graphite tile so it reads on both
  favicon.ico              16/32/48 on the tile, for pages and tools that ask for /favicon.ico
  icons/mark.svg           the app icon as SVG (tile + bars)
  icons/icon-192.png, icon-512.png, maskable-512.png, apple-touch-icon.png, shortcut-96.png
                           the installed app (manifest, iOS home screen, shortcuts)

Run: python3 scripts/make_icons.py (needs Pillow). Changing a drawing? Bump `?v=` in index.html and
manifest.webmanifest and CACHE in public/sw.js, or browsers keep showing the old icon."""
from pathlib import Path

from PIL import Image, ImageDraw

PUBLIC = Path(__file__).resolve().parent.parent / "frontend" / "public"
OUT = PUBLIC / "icons"

# Mark in ui.jsx: [x, height, colour] on a 29 x 28 grid, each bar 3 wide with round ends, centred on y = 14.
BARS = [(1, 9, 0), (6, 17, 0), (11, 26, 1), (16, 13, 1), (21, 22, 2), (26, 10, 2)]
LIGHT = ["#2563eb", "#db2777", "#047857"]   # --spk-0..2 in the light theme (styles.css)
DARK = ["#7aa2ff", "#ff7ab8", "#4fe0ac"]    # --spk-0..2 in the dark theme
TILE = "#0b0c0e"                            # --bg in the dark theme


def hex_rgb(h: str) -> tuple:
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def favicon_svg() -> str:
    # A 32-unit square around the 28 x 26 drawing: at 32 px (a tab on a sharp screen) every bar edge is on a pixel.
    rects = "".join(f'<rect class="c{c}" x="{x}" y="{14 - h / 2:g}" width="3" height="{h}" rx="1.5"/>' for x, h, c in BARS)
    css = ("".join(f".c{i}{{fill:{col}}}" for i, col in enumerate(LIGHT))
           + "@media (prefers-color-scheme:dark){" + "".join(f".c{i}{{fill:{col}}}" for i, col in enumerate(DARK)) + "}")
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-1 -2 32 32"><style>{css}</style>{rects}</svg>\n'


def mark_svg() -> str:
    rects = "".join(f'<rect x="{x}" y="{14 - h / 2:g}" width="3" height="{h}" rx="1.5" fill="{DARK[c]}"/>' for x, h, c in BARS)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect width="100" height="100" rx="22" fill="{TILE}"/>'
            f'<g transform="translate(12.5 15) scale(2.5)">{rects}</g></svg>\n')


def icon(size: int, art: float, rounded: bool, radius: float = 0.22) -> Image.Image:
    """The bars on the graphite tile; `art`: how much of the width the bars take."""
    s = size * 8  # draw large, then shrink, for smooth edges
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if rounded:
        d.rounded_rectangle([0, 0, s - 1, s - 1], radius=int(s * radius), fill=TILE)
    else:
        d.rectangle([0, 0, s, s], fill=TILE)  # maskable and iOS: full bleed, the system cuts the shape
    unit = s * art / 28                       # the bars span x 1..29 = 28 units
    ox, oy = (s - 28 * unit) / 2 - unit, s / 2 - 14 * unit
    for x, h, c in BARS:
        y = 14 - h / 2
        d.rounded_rectangle([ox + x * unit, oy + y * unit, ox + (x + 3) * unit, oy + (y + h) * unit],
                            radius=1.5 * unit, fill=hex_rgb(DARK[c]))
    return img.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "favicon.svg").write_text(favicon_svg())
    (OUT / "mark.svg").write_text(mark_svg())
    icon(32, 0.78, True, 0.2).save(OUT / "favicon-32.png")
    icon(48, 0.78, True, 0.2).save(PUBLIC / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    icon(192, 0.62, True).save(OUT / "icon-192.png")
    icon(512, 0.62, True).save(OUT / "icon-512.png")
    icon(512, 0.52, False).save(OUT / "maskable-512.png")   # inside the 80% safe zone
    icon(180, 0.60, False).convert("RGB").save(OUT / "apple-touch-icon.png")
    icon(96, 0.64, True).save(OUT / "shortcut-96.png")
    print("icons written to", OUT)
