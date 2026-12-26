"""Apply a self-contained visual theme to Platane/snk's real animation.

The upstream cell and movement keyframes are kept intact. Source files stay
outside assets/ so a failed generation cannot overwrite the styled outputs.
"""
import argparse
import math
import re
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

SVG = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG)
STYLE_VERSION = "emerald-arcade-1"

PALETTES = {
    "dark": {
        "card": "#0d1512", "card_end": "#111c17", "border": "#2b4033",
        "board": "#101a15", "board_border": "#273a2e", "fg": "#e6edf3",
        "muted": "#98ab9e", "tile_border": "#314138", "track": "#203027",
        "dots": ["#202d25", "#245f37", "#2e8c4c", "#42bb65", "#7de69a"],
        "head": ["#b5ffc5", "#51db79"], "body": ["#55df83", "#32bc67", "#238d50"],
        "edge": "#145d35", "eye": "#132c1b", "accent": "#76e598",
    },
    "light": {
        "card": "#ffffff", "card_end": "#f5faf6", "border": "#c9d9ce",
        "board": "#f2f8f3", "board_border": "#d6e4d8", "fg": "#1c3324",
        "muted": "#536f5c", "tile_border": "#d5e1d6", "track": "#e0ebe2",
        "dots": ["#e4eee5", "#b3e1be", "#77c98e", "#359e59", "#1e7942"],
        "head": ["#91e9a7", "#27b75b"], "body": ["#3ac86d", "#279d51", "#1d8344"],
        "edge": "#176331", "eye": "#123420", "accent": "#1a7f37",
    },
}


def el(name, attrs=None, content=None):
    element = ET.Element(f"{{{SVG}}}{name}", {k: str(v) for k, v in (attrs or {}).items()})
    if content is not None:
        element.text = content
    return element


def add(parent, name, attrs=None, content=None):
    child = el(name, attrs, content)
    parent.append(child)
    return child


def rect(parent, x, y, width, height, fill, rx=0, **extra):
    return add(parent, "rect", dict(x=x, y=y, width=width, height=height,
                                    fill=fill, rx=rx, **extra))


def label(parent, x, y, value, color, size, weight=400, anchor="start"):
    return add(parent, "text", {"x": x, "y": y, "fill": color,
        "font-size": size, "font-weight": weight, "text-anchor": anchor}, value)


def gradient(defs, name, start, end, diagonal=False):
    g = add(defs, "linearGradient", {"id": name, "x1": "0%", "y1": "0%",
        "x2": "100%" if diagonal else "0%", "y2": "100%"})
    add(g, "stop", {"offset": "0%", "stop-color": start})
    add(g, "stop", {"offset": "100%", "stop-color": end})


def orientation_css(css):
    """Derive discrete head turns from the upstream head's actual movement."""
    match = re.search(r"@keyframes\s+s0\s*\{((?:[^{}]*\{[^{}]*\})+)\}", css)
    duration = re.search(r"\.s\{[^}]*?(\d+(?:\.\d+)?ms)", css)
    if not match or not duration:
        raise ValueError("Unsupported snake head animation format")
    frames = {}
    for selectors, x, y in re.findall(
        r"([\d.,% ]+)\{transform:translate\((-?[\d.]+)px,(-?[\d.]+)px\)\}",
        match.group(1),
    ):
        for pct in selectors.split(","):
            frames[float(pct.strip().removesuffix("%"))] = (float(x), float(y))
    if not frames:
        raise ValueError("Snake head keyframes are empty")
    ordered = sorted(frames.items())
    turns = []
    previous_angle = None
    for index, (percent, (x, y)) in enumerate(ordered):
        # The compressed upstream animation groups identical positions.
        # Find the next distinct position in chronological order.
        angle = previous_angle if previous_angle is not None else 0
        for step in range(1, len(ordered) + 1):
            _, (nx, ny) = ordered[(index + step) % len(ordered)]
            dx, dy = nx - x, ny - y
            if dx or dy:
                angle = (0 if dx > 0 else 180) if abs(dx) >= abs(dy) else (90 if dy > 0 else 270)
                break
        if angle != previous_angle or index == 0:
            turns.append(f"{percent:g}%{{transform:rotate({angle}deg)}}")
            previous_angle = angle
    if ordered[0][0] != 0:
        raise ValueError("Snake head animation lacks a start frame")
    return ("@keyframes profileHeadTurn{" + "".join(turns) + "}"
            + ".profile-face{transform-box:fill-box;transform-origin:center;"
            + f"animation:profileHeadTurn {duration.group(1)} steps(1,end) infinite"
            + "}")


def style_snake(source, mode):
    p = PALETTES[mode]
    original = ET.fromstring(source)
    if original.get("data-profile-snake-style") == STYLE_VERSION:
        return source
    original_style = original.find(f"{{{SVG}}}style")
    if original_style is None or not original_style.text:
        raise ValueError("Source is missing its animation stylesheet")
    css = original_style.text
    cells, progress, segments = [], [], []
    for item in original.findall(f"{{{SVG}}}rect"):
        classes = item.get("class", "").split()
        if "c" in classes:
            cells.append(item)
        elif "u" in classes:
            progress.append(item)
        elif "s" in classes:
            segments.append(item)
    if not cells or not segments or not progress:
        raise ValueError("Unexpected contribution snake structure")
    if not all(re.search(r"\bs\d+\b", item.get("class", "")) for item in segments):
        raise ValueError("Unexpected segment classes")
    positions = [(float(x), float(y)) for x, y in re.findall(
        r"transform:translate\((-?[\d.]+)px,(-?[\d.]+)px\)", css)]
    if not positions:
        raise ValueError("Missing movement keyframes")
    board_right = math.ceil(max(max(float(c.get("x")) + 14 for c in cells),
                               max(x + 16 for x, _ in positions),
                               max(float(u.get("x")) + float(u.get("width")) for u in progress)))
    route_top = min(-16, min(y for _, y in positions))
    route_bottom = max(128, max(y + 16 for _, y in positions))
    if min(x for x, _ in positions) < -16:
        raise ValueError("Unsupported route extending outside the left board")
    top = route_top - 42
    header_y = route_top - 16
    bottom = route_bottom + 54
    width = board_right + 40
    height = bottom - top
    root = el("svg", {"viewBox": f"-28 {top} {width} {height}", "width": width,
        "height": height, "role": "img", "aria-labelledby": "snake-title snake-desc",
        "data-profile-snake-style": STYLE_VERSION})
    add(root, "title", {"id": "snake-title"}, "Contribution snake")
    add(root, "desc", {"id": "snake-desc"},
        "Animated snake consuming real GitHub contribution tiles; generated with Platane/snk.")
    dots = p["dots"]
    variables = ":root{--cb:" + p["tile_border"] + ";--cs:" + p["body"][0] + ";--ce:" + dots[0]
    variables += "".join(f";--c{i}:{color}" for i, color in enumerate(dots)) + "}"
    # Keep the movement, tile consumption and bar-collection keyframes.
    extra_css = (variables + ".c{width:12.8px;height:12.8px;stroke-width:.55px}"
        + orientation_css(css)
        + "@media(prefers-reduced-motion:reduce){.c,.u,.s,.profile-face{animation-play-state:paused}}")
    add(root, "style", content=css + extra_css)
    defs = add(root, "defs")
    gradient(defs, "profile-card", p["card"], p["card_end"], True)
    gradient(defs, "profile-head", *p["head"])
    for index, color in enumerate(p["body"]):
        gradient(defs, f"profile-body-{index}", color, p["edge"])
    bar_width = math.ceil(max(float(u.get("x")) + float(u.get("width")) for u in progress))
    bar_y = route_bottom + 27
    clipping = add(defs, "clipPath", {"id": "profile-meter-clip"})
    rect(clipping, 0, bar_y, bar_width, 10, "#ffffff", 5)

    # Lightweight SVG chrome; no remote assets or scripts.
    rect(root, -27, top + 1, width - 2, height - 2, "url(#profile-card)", 13,
         stroke=p["border"], **{"stroke-width": "1"})
    chrome = add(root, "g", {"font-family": "system-ui,Segoe UI,Arial,sans-serif"})
    # Small snake motif identifies the animation separately from the calendar.
    add(chrome, "path", {"d": f"M1 {header_y-2}h8q4 0 4-4t4-4h3",
        "fill": "none", "stroke": p["accent"], "stroke-width": "2.8",
        "stroke-linecap": "round"})
    add(chrome, "circle", {"cx": 21, "cy": header_y - 10, "r": "2.5", "fill": p["accent"]})
    label(chrome, 33, header_y, "Contribution Snake", p["fg"], 17, 650)
    legend_x = board_right - 145
    label(chrome, legend_x - 9, header_y - 1, "Less", p["muted"], 11, anchor="end")
    for index, color in enumerate(dots):
        rect(chrome, legend_x + 15 * index, header_y - 12, 12, 12, color, 2,
             stroke=p["tile_border"], **{"stroke-width": ".5"})
    label(chrome, legend_x + 78, header_y - 1, "More", p["muted"], 11)
    rect(root, -8, route_top - 4, board_right + 16, route_bottom - route_top + 8,
         p["board"], 9, stroke=p["board_border"], **{"stroke-width": ".7"})
    grid = add(root, "g", {"id": "profile-contributions"})
    for cell in cells:
        # Explicit geometry also helps SVG renderers that don't apply CSS sizes.
        cell.set("x", f"{float(cell.get('x'))-.4:g}")
        cell.set("y", f"{float(cell.get('y'))-.4:g}")
        for key, val in {"width": "12.8", "height": "12.8", "rx": "2.8", "ry": "2.8"}.items():
            cell.set(key, val)
        grid.append(cell)
    footer = add(root, "g", {"font-family": "system-ui,Segoe UI,Arial,sans-serif"})
    label(footer, 0, route_bottom + 18, "Contributions collected", p["muted"], 12, 500)
    rect(footer, 0, bar_y, bar_width, 10, p["track"], 5)
    meter = add(footer, "g", {"clip-path": "url(#profile-meter-clip)"})
    for segment in progress:
        segment.set("y", str(bar_y))
        segment.set("height", "10")
        meter.append(segment)

    # Preserve the exact movement class on each group, draw tail to head.
    # The eyes turn with the original head trajectory.
    for segment in reversed(segments):
        classes = segment.get("class")
        index = int(re.search(r"\bs(\d+)\b", classes).group(1))
        g = add(root, "g", {"class": classes})
        if index == 0:
            rect(g, -.6, -.6, 17.2, 17.2, p["accent"], 5, opacity=".13")
            rect(g, .4, .4, 15.2, 15.2, "url(#profile-head)", 4.6,
                 stroke=p["edge"], **{"stroke-width": ".6"})
            face = add(g, "g", {"class": "profile-face"})
            # The invisible square fixes the rotation center to the head.
            rect(face, 0, 0, 16, 16, "#ffffff", opacity="0")
            for eye_y in (4.9, 11.1):
                add(face, "circle", {"cx": "11", "cy": eye_y, "r": "1.65", "fill": p["eye"]})
                add(face, "circle", {"cx": "11.45", "cy": eye_y-.45, "r": ".48", "fill": "#ffffff"})
        else:
            size = max(10.5, 15 - (index - 1) * 1.4)
            offset = (16 - size) / 2
            color_index = min(index - 1, len(p["body"]) - 1)
            rect(g, offset, offset, size, size, f"url(#profile-body-{color_index})", size*.29,
                 stroke=p["edge"], **{"stroke-width": ".5"})
    return ET.tostring(root, encoding="unicode") + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=Path(".profile-snake-raw"))
    parser.add_argument("--output-dir", type=Path, default=Path("assets"))
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    failed = False
    for mode in PALETTES:
        name = f"snake-{mode}.svg"
        source, target = args.source_dir / name, args.output_dir / name
        try:
            output = style_snake(source.read_text(encoding="utf-8"), mode)
            # Validate XML before touching the previously committed visual.
            ET.fromstring(output)
            tmp = target.with_suffix(".svg.tmp")
            tmp.write_text(output, encoding="utf-8")
            tmp.replace(target)
            print(f"Styled {target}")
        except (OSError, ET.ParseError, ValueError) as exc:
            failed = True
            print(f"::warning::Could not style {name}; keeping previous output: {exc}", file=sys.stderr)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
