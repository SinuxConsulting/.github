#!/usr/bin/env python3
"""Draw the Sinux Consulting page: three pictures in light and dark, plus profile/README.md.

Every word in the pictures is drawn as glyph outlines, so they look the same everywhere and
need no web fonts. The only motion is CSS inside each SVG; there are no scripts.

    SINUX_DISPLAY_FONT=/path/to/heading-font.ttf python render.py

The heading font is licensed, so it is not in this repo. Poppins and JetBrains Mono are.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "profile"
FONTS = ROOT / "fonts"
W, PAD = 880, 48

THEMES = {
    "dark": {
        "card": "#0A0D14", "border": "#232936", "fg": "#F4F6FB", "muted": "#A9B3C6", "hair": "#2A3140",
        "accent": "#01A0A6", "line": "#01A0A6", "arm": "#066F79", "band": "#0A98A8", "ghost": ".07",
        "sinuxmod": ("#A1E635", "#A1E635"), "relay": ("#FF6B35", "#FF6B35"), "signals": ("#8B7BFF", "#8B7BFF"),
    },
    "light": {
        "card": "#FBFCFD", "border": "#DDE3EA", "fg": "#0A0D14", "muted": "#4B5668", "hair": "#D5DCE5",
        "accent": "#00676E", "line": "#01A0A6", "arm": "#066F79", "band": "#0A98A8", "ghost": ".07",
        "sinuxmod": ("#4D7C0F", "#65A30D"), "relay": ("#C2410C", "#FF6B35"), "signals": ("#5B4BD6", "#8B7BFF"),
    },
}


def fmt(v: float) -> str:
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


class Face:
    """One font file: shapes text with HarfBuzz, draws glyphs with fontTools."""

    def __init__(self, key: str, path: Path):
        self.key = key
        self.font = hb.Font(hb.Face(path.read_bytes()))
        self.upem = self.font.face.upem
        tt = TTFont(path)
        self.glyphs, self.order = tt.getGlyphSet(), tt.getGlyphOrder()
        self._paths: dict[int, str] = {}

    def shape(self, text: str):
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(self.font, buf, {"kern": True, "liga": True})
        return [(i.codepoint, p.x_advance, p.x_offset, p.y_offset)
                for i, p in zip(buf.glyph_infos, buf.glyph_positions)]

    def path(self, gid: int) -> str:
        if gid not in self._paths:
            pen = SVGPathPen(self.glyphs, lambda v: fmt(round(v, 1)))
            self.glyphs[self.order[gid]].draw(pen)
            self._paths[gid] = pen.getCommands()
        return self._paths[gid]

    def width(self, text: str, size: float, tracking: float = 0.0) -> float:
        g = self.shape(text)
        return (sum(x[1] for x in g) + tracking * self.upem * max(len(g) - 1, 0)) * size / self.upem


def display_font() -> Path:
    p = os.environ.get("SINUX_DISPLAY_FONT")
    if not p or not Path(p).is_file():
        raise SystemExit("Set SINUX_DISPLAY_FONT to the heading font file (licensed, not in this repo).")
    return Path(p)


F: dict[str, Face] = {}


def load_fonts():
    F.update({
        "head": Face("c", display_font()),
        "text": Face("p", FONTS / "Poppins-Regular.ttf"),
        "textM": Face("q", FONTS / "Poppins-Medium.ttf"),
        "textB": Face("r", FONTS / "Poppins-SemiBold.ttf"),
        "mono": Face("j", FONTS / "JetBrainsMono-Regular.ttf"),
        "monoM": Face("k", FONTS / "JetBrainsMono-Medium.ttf"),
    })


class Svg:
    def __init__(self, height: float, label: str, t: dict):
        self.h, self.label = height, label
        self.defs: dict[str, str] = {}
        self.extra: list[str] = []
        self.body: list[str] = [
            f'<rect x=".5" y=".5" width="{W - 1}" height="{fmt(height - 1)}" rx="16" fill="{t["card"]}" stroke="{t["border"]}"/>']

    def text(self, face: str, s: str, x: float, y: float, size: float, fill: str,
             anchor: str = "start", tracking: float = 0.0) -> str:
        f = F[face]
        scale, track = size / f.upem, tracking * f.upem
        width = f.width(s, size, tracking)
        x -= {"start": 0, "middle": width / 2, "end": width}[anchor]
        uses, pen = [], 0.0
        for gid, adv, xo, yo in f.shape(s):
            d = f.path(gid)
            if d:
                ref = f"{f.key}{gid}"
                self.defs[ref] = d
                attrs = f'href="#{ref}"' + (f' x="{fmt(pen + xo)}"' if pen + xo else "") + (f' y="{fmt(yo)}"' if yo else "")
                uses.append(f"<use {attrs}/>")
            pen += adv + track
        sc = f"{scale:.6f}".rstrip("0")
        return f'<g fill="{fill}" transform="translate({fmt(x)} {fmt(y)}) scale({sc} -{sc})">{"".join(uses)}</g>'

    def add(self, *parts: str):
        self.body.extend(parts)

    def render(self) -> str:
        defs = "".join(f'<path id="{k}" d="{v}"/>' for k, v in self.defs.items()) + "".join(self.extra)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{fmt(self.h)}" viewBox="0 0 {W} {fmt(self.h)}" '
                f'role="img" aria-label="{esc(self.label)}"><title>{esc(self.label)}</title><style>{CSS}</style>'
                f"<defs>{defs}</defs>{''.join(self.body)}</svg>\n")


CSS = (
    "@keyframes up{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}"
    "@keyframes fade{from{opacity:0}to{opacity:1}}"
    "@keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}"
    "@keyframes draw{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}"
    "@keyframes pulse{0%{opacity:.6;transform:scale(1)}100%{opacity:0;transform:scale(3)}}"
    ".up{animation:up .7s cubic-bezier(.16,1,.3,1) both}"
    ".fade{animation:fade .7s ease-out both}"
    ".grow{transform-box:fill-box;transform-origin:left center;animation:grow .8s cubic-bezier(.16,1,.3,1) both}"
    ".draw{animation:draw 1.1s cubic-bezier(.16,1,.3,1) both}"
    ".pulse{transform-box:fill-box;transform-origin:center;animation:pulse 2.2s ease-out infinite}"
    "@media (prefers-reduced-motion:reduce){*{animation:none!important}.pulse{display:none}}"
)


def delay(s: float) -> str:
    return f' style="animation-delay:{fmt(s)}s"'


def mark(x: float, y: float, height: float, arm: str, band: str, extra: str = "") -> str:
    """The Sinux mark: two arms of the hexagon and the two bands of the S, 76.08 by 100."""
    d = re.search(r' d="([^"]+)"', (ROOT / "icons/mark.svg").read_text(encoding="utf-8")).group(1)
    parts = [p + "Z" for p in d.split("Z") if p]
    return (f'<g transform="translate({fmt(x)} {fmt(y)}) scale({fmt(height / 100)})"{extra}>'
            f'<path fill="{arm}" d="{"".join(parts[:2])}"/><path fill="{band}" d="{"".join(parts[2:])}"/></g>')


def icon(svg: Svg, key: str, x: float, y: float, size: float) -> str:
    """A product's app icon, drawn from its own file. Its gradients go in the picture's defs."""
    src = (ROOT / f"icons/{key}.svg").read_text(encoding="utf-8")
    defs = re.search(r"<defs>([\s\S]*?)</defs>", src).group(1)
    body = src.split("</defs>", 1)[1].rsplit("</svg>", 1)[0]
    body = re.sub(r"<rect[^>]*-grain\)[^>]*/>", "", body)      # film grain: invisible at this size, slow to draw
    used = set(re.findall(r"url\(#([^)]+)\)", body))
    for m in re.finditer(r'<(linearGradient|radialGradient|filter|clipPath|mask) id="([^"]+)"[\s\S]*?</\1>', defs):
        if m.group(2) in used:
            svg.extra.append(re.sub(r"\s*\n\s*", "", m.group(0)))
    return f'<g transform="translate({fmt(x)} {fmt(y)}) scale({size / 512:.5f})">{re.sub(chr(10) + r" *", "", body)}</g>'


def heading(svg: Svg, t: dict, lines: list[str], y: float, size: float, gap: float) -> None:
    size = min([size] + [size * (W - 2 * PAD) / F["head"].width(ln, size) for ln in lines])
    svg.add(f'<g class="up"{delay(.1)}>{svg.text("head", lines[0], PAD - 1, y, size, t["fg"])}</g>')
    svg.add(f'<g class="up"{delay(.25)}>{svg.text("head", lines[1], PAD - 1, y + gap, size, t["accent"])}</g>')


def opening(p: dict, t: dict) -> Svg:
    h = 344
    svg = Svg(h, f"Sinux Consulting. {' '.join(p['headline'])} {p['sub']} In Malaysia and the US.", t)
    svg.extra.append(f'<clipPath id="card"><rect width="{W}" height="{h}" rx="16"/></clipPath>')
    svg.add(f'<g clip-path="url(#card)"><g class="fade"{delay(.3)}>{mark(588, -72, 488, t["band"], t["band"], f""" opacity="{t["ghost"]}" """.rstrip())}</g></g>')
    svg.add(f'<g class="fade">{mark(PAD, 40, 50, t["arm"], t["band"])}'
            f'{svg.text("head", "SINUX", PAD + 54, 65, 27, t["fg"], tracking=.02)}'
            f'{svg.text("head", "CONSULTING", PAD + 54, 84, 10.9, t["muted"], tracking=.243)}</g>')
    sw = F["monoM"].width(p["status"], 12, .16)
    dx = W - PAD - sw - 16
    svg.add(f'<g class="fade"{delay(.2)}><circle class="pulse" cx="{fmt(dx)}" cy="62" r="4" fill="{t["line"]}"/>'
            f'<circle cx="{fmt(dx)}" cy="62" r="4" fill="{t["line"]}"/>'
            f'{svg.text("monoM", p["status"], W - PAD, 66, 12, t["muted"], anchor="end", tracking=.16)}</g>')
    heading(svg, t, p["headline"], 172, 57, 64)
    svg.add(f'<g class="up"{delay(.4)}>{svg.text("text", p["sub"], PAD, 282, 18, t["muted"])}</g>')
    svg.add(f'<rect class="grow" x="{PAD}" y="{h - 34}" width="56" height="2" fill="{t["line"]}"{delay(.7)}/>')
    return svg


def fit(face: str, s: str, size: float, room: float) -> float:
    w = F[face].width(s, size)
    return size if w <= room else size * room / w


def products(p: dict, t: dict) -> Svg:
    h = 492
    label = ("Our products. " + " ".join(p["products_head"]) + " "
             + " ".join(f"{q['name']}, {q['kind'].lower()}: {'; '.join(s[0].lower() + s[1:] if not s.startswith('AI') else s for s in q['steps'])}." for q in p["products"]))
    svg = Svg(h, label, t)
    svg.add(f'<g class="fade">{svg.text("monoM", "OUR PRODUCTS", PAD, 62, 12, t["muted"], tracking=.16)}</g>')
    heading(svg, t, p["products_head"], 116, 34, 42)
    svg.add(f'<g class="up"{delay(.35)}>{svg.text("text", p["products_sub"], PAD, 194, 15.5, t["muted"])}</g>')
    gap = 32
    col = (W - 2 * PAD - 2 * gap) / 3
    top = 236
    for i, q in enumerate(p["products"]):
        x, d = PAD + i * (col + gap), .45 + .15 * i
        ink, dot = t[q["key"]]
        svg.add(f'<rect class="grow" x="{fmt(x)}" y="{top}" width="{fmt(col)}" height="2" fill="{dot}"{delay(d)}/>')
        svg.add(f'<g class="up"{delay(d + .1)}>{icon(svg, q["key"], x, top + 24, 48)}'
                f'{svg.text("head", q["name"], x + 62, top + 45, fit("head", q["name"], 17.5, col - 64), t["fg"])}'
                f'{svg.text("textM", q["kind"], x + 62, top + 66, fit("textM", q["kind"], 13.5, col - 64), ink)}</g>')
        y0, step = top + 112, 44
        svg.add(f'<path class="draw" d="M{fmt(x + 6)} {y0}V{y0 + 2 * step}" stroke="{dot}" stroke-width="2" pathLength="1" '
                f'stroke-dasharray="1" fill="none"{delay(d + .5)}/>')
        for k, s in enumerate(q["steps"]):
            y = y0 + k * step
            last = k == 2
            svg.add(f'<g class="fade"{delay(d + .6 + .25 * k)}>'
                    f'<circle cx="{fmt(x + 6)}" cy="{y}" r="6" fill="{dot if last else t["card"]}" stroke="{dot}" stroke-width="2"/>'
                    f'{svg.text("textM" if last else "text", s, x + 26, y + 5, fit("text", s, 14, col - 28), t["fg"] if last else t["muted"])}</g>')
    return svg


def sites(p: dict, t: dict) -> Svg:
    rows = (len(p["sites"]) + 1) // 2
    top, rh = 196, 58
    h = top + rows * rh + 26
    svg = Svg(h, "Sites. " + " ".join(p["sites_head"]) + " "
              + "; ".join(f"{s['name']}, {s['what'].lower()}, {s['where'][0].lower() + s['where'][1:] if s['where'].startswith('On ') else s['where']}" for s in p["sites"]) + ".", t)
    svg.add(f'<g class="fade">{svg.text("monoM", "CLIENT SITES", PAD, 62, 12, t["muted"], tracking=.16)}</g>')
    heading(svg, t, p["sites_head"], 116, 34, 42)
    gap = 32
    col = (W - 2 * PAD - gap) / 2
    for i, s in enumerate(p["sites"]):
        x, y = PAD + (i % 2) * (col + gap), top + (i // 2) * rh
        d = .4 + .07 * i
        svg.add(f'<line x1="{fmt(x)}" y1="{y}" x2="{fmt(x + col)}" y2="{y}" stroke="{t["hair"]}"/>')
        svg.add(f'<g class="up"{delay(d)}><rect x="{fmt(x)}" y="{y + 18}" width="4" height="24" rx="2" fill="{s["color"]}"/>'
                f'{svg.text("textB", s["name"], x + 18, y + 35, 15.5, t["fg"])}'
                f'{svg.text("textM", s["what"], x + col, y + 27, 13, t["fg"], anchor="end")}'
                f'{svg.text("text", s["where"], x + col, y + 45, 12.5, t["muted"], anchor="end")}</g>')
    return svg


def picture(name: str, alt: str, link: str | None = None) -> str:
    img = (f'<picture>\n  <source media="(prefers-color-scheme: dark)" srcset="assets/{name}-dark.svg">\n'
           f'  <img alt="{esc(alt)}" src="assets/{name}-light.svg" width="100%">\n</picture>')
    return f'<a href="{link}">\n{img}\n</a>' if link else img


def readme(p: dict, labels: dict) -> str:
    links = " · ".join(f"[{t}]({u})" for t, u in p["links"])
    rows = ["| Product | What it does |", "|---|---|"]
    rows += [f"| **[{q['name']}]({q['url']})**<br><sub>{q['kind'].replace(' ', '&nbsp;').replace('-', '&#8209;')}</sub> | {q['blurb']} |" for q in p["products"]]
    shown = [s for s in p["sites"] if s.get("image")]
    grid = ["<table>"]
    for i in range(0, len(shown), 3):
        grid.append("<tr>")
        grid += [f'<td width="33%"><a href="{s["url"]}"><img src="assets/{s["image"]}" alt="{esc(s["name"])} home page"></a></td>' for s in shown[i:i + 3]]
        grid.append("</tr>")
    grid.append("</table>")
    rest = " · ".join(f"[{s['name']}]({s['url']})" for s in p["sites"] if not s.get("image"))
    return "\n".join([picture("opening", labels["opening"], p["site"]), "", p["intro"], "", links, "", "<br>", "",
                      picture("products", labels["products"]), "", *rows, "", "<br>", "",
                      picture("sites", labels["sites"]), "", *grid, "", f"Also built by us: {rest}", "", "<br>", "", p["closing"], ""])


def main():
    p = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))
    load_fonts()
    (OUT / "assets").mkdir(parents=True, exist_ok=True)
    labels = {}
    for theme, t in THEMES.items():
        for name, svg in (("opening", opening(p, t)), ("products", products(p, t)), ("sites", sites(p, t))):
            (OUT / "assets" / f"{name}-{theme}.svg").write_text(svg.render(), encoding="utf-8", newline="\n")
            labels[name] = svg.label
    (OUT / "README.md").write_text(readme(p, labels), encoding="utf-8", newline="\n")
    print("Drew", ", ".join(labels), "in light and dark")


if __name__ == "__main__":
    main()
