"""Generate public GitHub analytics as local SVGs (stdlib only)."""
import json
import os
import sys
from collections import Counter
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import quote
from html import escape

USER = os.environ.get("PROFILE_USER", "rupeshsurve01")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
METRICS = os.environ.get("METRICS_TOKEN", "") or TOKEN
OUT = Path("assets")
PROJECTS = {
    "EyeGuard": "EyeGuard",
    "examnova-saas-platform": "ExamNova",
    "career-pilot-ai": "CareerPilot AI",
    "smart-route-finder": "Smart Route Finder",
}
THEMES = {
    "dark": ("#0d1117", "#30363d", "#e6edf3", "#9da9b8", "#39d353", "#12241a"),
    "light": ("#ffffff", "#d0d7de", "#153320", "#57606a", "#1a7f37", "#edf7ef"),
}
def api(path, payload=None, token=TOKEN):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-analytics"}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = None
    if payload is not None:
        data = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    with urlopen(Request("https://api.github.com" + path, data=data, headers=headers), timeout=30) as response:
        return json.load(response)

def repositories():
    result = []
    for page in range(1, 101):
        batch = api(f"/users/{quote(USER)}/repos?type=owner&per_page=100&page={page}")
        result.extend(r for r in batch if not r["private"] and not r["fork"] and not r["archived"])
        if len(batch) < 100:
            return result
    raise RuntimeError("Repository pagination limit reached")

def calendar():
    q = """query($login:String!){user(login:$login){contributionsCollection{
       contributionCalendar{totalContributions weeks{contributionDays{date contributionCount weekday}}}
    }}}"""
    response = api("/graphql", {"query": q, "variables": {"login": USER}}, METRICS)
    if response.get("errors"):
        raise RuntimeError("Contribution calendar API returned errors")
    return response["data"]["user"]["contributionsCollection"]["contributionCalendar"]

def text(x, y, s, fill, size=15, weight=400, anchor="start"):
    return f'<text x="{x}" y="{y}" fill="{fill}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}">{escape(str(s))}</text>'

def rect(x, y, w, h, fill, stroke="none", radius=8):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{fill}" stroke="{stroke}"/>'

def poly(points, fill):
    return '<polygon points="' + " ".join(f"{x:.1f},{y:.1f}" for x,y in points) + f'" fill="{fill}"/>'

def save(name, mode, title, width, height, content):
    bg, border, fg, muted, accent, panel = THEMES[mode]
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
           f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="title">'
           f'<title id="title">{escape(title)}</title><g font-family="system-ui,Segoe UI,Arial,sans-serif">'
           + rect(0.5, 0.5, width-1, height-1, bg, border, 12) + "".join(content) + "</g></svg>\n")
    (OUT / f"{name}-{mode}.svg").write_text(svg, encoding="utf-8")

def overview(mode, repos, langs):
    bg, border, fg, muted, accent, panel = THEMES[mode]
    c = [text(24, 36, "GitHub overview", fg, 23, 650),
         text(24, 58, "Public, owned, non-fork repositories · archived repos excluded", muted, 12)]
    tiles = [("Repositories", len(repos)), ("Stars received", sum(r["stargazers_count"] for r in repos)),
             ("Forks received", sum(r["forks_count"] for r in repos))]
    for i, (label, value) in enumerate(tiles):
        x = 24 + i*246
        c += [rect(x, 76, 232, 78, panel), text(x+14, 111, value, accent, 28, 700),
              text(x+14, 139, label, muted, 13)]
    c += [text(24, 188, "Language distribution", fg, 17, 650),
          text(24, 208, "GitHub Linguist bytes, not proficiency", muted, 12)]
    total = sum(langs.values())
    for i, (name, count) in enumerate(langs.most_common(6)):
        y = 236 + 26*i
        pct = count / total * 100
        c += [text(24, y+10, name, fg, 12), rect(155, y, 510, 10, panel, radius=5),
              rect(155, y, 510*pct/100, 10, accent, radius=5),
              text(744, y+10, f"{pct:.1f}%", muted, 12, anchor="end")]
    if not total:
        c.append(text(24, 252, "No language bytes reported.", muted))
    save("github-overview", mode, "Public repository statistics and language distribution", 780, 406, c)

def projects(mode, repos):
    bg, border, fg, muted, accent, panel = THEMES[mode]
    by_name = {r["name"].lower(): r for r in repos}
    c = [text(24, 36, "Project activity", fg, 22, 650),
         text(24, 57, "Live repository metadata · refreshed daily", muted, 12)]
    for i, (slug, name) in enumerate(PROJECTS.items()):
        r = by_name.get(slug.lower())
        x, y = 24+(i%2)*374, 76+(i//2)*88
        c += [rect(x, y, 358, 76, panel), text(x+14, y+27, name, fg, 16, 650)]
        label = (f'{r["language"] or "Not classified"}  ·  Stars {r["stargazers_count"]}  ·  Forks {r["forks_count"]}'
                 if r else "Public metadata unavailable")
        c.append(text(x+14, y+53, label, muted, 13))
    save("project-activity", mode, "Featured repository stars, forks and primary languages", 780, 260, c)

def isometric(mode, data):
    """Draw the diagonal contribution grid with taller columns and live activity totals."""
    import math

    weeks = data["weeks"]
    n_weeks = max(1, len(weeks))
    days = {(i, d["weekday"]): d for i, week in enumerate(weeks)
            for d in week["contributionDays"] if 0 <= d["weekday"] < 7}
    peak = max((day["contributionCount"] for day in days.values()), default=0) or 1

    # Equal isometric axes: every week runs down-right, every weekday down-left.
    width, pad = 900, 28
    dx = (width - 2 * pad) / (n_weeks + 7)
    dy = dx / math.sqrt(3)
    max_height = 8.25 * dx
    heights = {cell: max(1.5, max_height * d["contributionCount"] / peak)
               if d["contributionCount"] else 0 for cell, d in days.items()}
    min_y = min([0] + [(i + j) * dy - h for (i, j), h in heights.items()])
    ox, oy = pad + 7 * dx, pad - min_y
    height = math.ceil((n_weeks + 7) * dy - min_y + 2 * pad)
    # Keep the summary inside the upper-right triangle. Use the actual
    # heights of columns reaching that region rather than a worst-case
    # global peak, preserving the preferred diagonal whenever possible.
    stats_x, stats_bottom = 545, 210
    near_summary = [oy + (i + j) * dy - heights[i, j] for i, j in days
                    if ox + (i + 1 - j) * dx >= stats_x - 8]
    safe_y = min(near_summary, default=height)
    extra_top = max(0, math.ceil(stats_bottom + 16 - safe_y))
    oy += extra_top
    height += extra_top

    # Pale inactive tiles echo classic isometric calendars; green columns
    # darken and grow with the day's contribution count.
    base, grid = (("#e5e9eb", "#adb8bf") if mode == "dark"
                  else ("#e7ecef", "#b9c3cb"))
    greens = [
        ("#8ed39f", "#50a66b", "#71bf86"),
        ("#52bc79", "#277e47", "#3b9e60"),
        ("#279c56", "#155e35", "#1e7b45"),
        ("#207b47", "#10512d", "#17643a"),
    ]

    def point(i, j, z=0):
        return ox + (i - j) * dx, oy + (i + j) * dy - z

    def face(points, fill, stroke="none"):
        coords = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
        return (f'<polygon points="{coords}" fill="{fill}" stroke="{stroke}" '
                'stroke-width=".45" stroke-linejoin="round"/>')

    def tooltip(i, j, day):
        date = day.get("date") or f"Week {i + 1} · day {j + 1}"
        n = day["contributionCount"]
        return escape(f"{date}: {n} contribution" + ("" if n == 1 else "s"))

    # Draw the ground first so adjacent tiles remain a continuous platform.
    cells = sorted(days, key=lambda cell: (sum(cell), cell[0]))
    c = []
    for i, j in cells:
        day = days[i, j]
        n = day["contributionCount"]
        corners = [point(i, j), point(i + 1, j),
                   point(i + 1, j + 1), point(i, j + 1)]
        c.append(f'<g data-week="{i}" data-weekday="{j}" data-count="{n}">'
                 f'<title>{tooltip(i, j, day)}</title>{face(corners, base, grid)}</g>')

    # Draw columns back-to-front for consistent depth occlusion.
    for i, j in cells:
        day = days[i, j]
        n = day["contributionCount"]
        if n <= 0:
            continue
        h = heights[i, j]
        ratio = n / peak
        level = 0 if ratio <= .12 else 1 if ratio <= .30 else 2 if ratio <= .56 else 3
        top, left, right = greens[level]
        inset = .025
        a, b = i + inset, j + inset
        d, e = i + 1 - inset, j + 1 - inset
        back, r, front, l = point(a, b), point(d, b), point(d, e), point(a, e)
        back_t, r_t, front_t, l_t = (point(a, b, h), point(d, b, h),
                                        point(d, e, h), point(a, e, h))
        c.append(f'<g class="column"><title>{tooltip(i, j, day)}</title>'
                 + face([l_t, front_t, front, l], left)
                 + face([front_t, r_t, r, front], right)
                 + face([back_t, r_t, front_t, l_t], top) + "</g>")

    # All statistics come from the very same calendar cells. A zero on
    # the last date does not end a streak that still has today to continue.
    _, _, fg, muted, accent, _ = THEMES[mode]
    total = sum(d["contributionCount"] for d in days.values())
    active_days = sum(d["contributionCount"] > 0 for d in days.values())
    counts = {i * 7 + j: day["contributionCount"] for (i, j), day in days.items()}
    longest = streak = 0
    previous_slot = None
    for slot in sorted(counts):
        if counts[slot] > 0:
            streak = streak + 1 if previous_slot is not None and slot == previous_slot + 1 else 1
            previous_slot = slot
            longest = max(longest, streak)
        else:
            streak, previous_slot = 0, None

    last_slot = max(counts, default=-1)
    if not counts.get(last_slot, 0):
        last_slot -= 1
    current = 0
    while counts.get(last_slot, 0) > 0:
        current += 1
        last_slot -= 1
    best_day = max(counts.values(), default=0)
    average = total / len(counts) if counts else 0

    # Compact, original outline glyphs and text-only groups. The accents
    # follow GitHub's green palette rather than adding a competing color.
    glyphs = {
        "stack": '<rect x="9" y="3.5" width="11" height="17" rx="2"/><path d="M6 5H4a1 1 0 0 0-1 1v12a1 1 0 0 0 1 1h2"/>',
        "flame": '<path d="M12 2c1 4.5-3.4 6.2-2.7 10.3C7.9 11.6 7 10 7 8.2 4.8 10.8 4 13 4 15.2a8 8 0 0 0 16 0c0-4.5-3.7-8.9-8-13.2Z"/><path d="M12 14c2.4 2.5 3 4.5 0 6-2.8-1.5-2.3-3.5 0-6Z"/>',
        "spark": '<path d="M12 2v20M2 12h20M5 5l14 14M19 5 5 19"/>',
        "activity": '<path d="M2 12h5m10 0h5"/><circle cx="12" cy="12" r="4"/>',
        "peak": '<path d="M12 3v13M7 8l5-5 5 5M3 20h2m4 0h2m4 0h2m4 0h1"/>',
        "average": '<path d="M12 3v6m-4-3 4 4 4-4M3 12h2m4 0h2m4 0h2m4 0h1M12 21v-6m-4 3 4-4 4 4"/>',
        "calendar": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4m10-4v4M3 10h18m-13 5 3 3 5-5"/>',
    }

    def icon(name, y, color):
        return (f'<g transform="translate({stats_x},{y-17}) scale(.8)" fill="none" '
                f'stroke="{color}" stroke-width="1.8" stroke-linecap="round" '
                f'stroke-linejoin="round">{glyphs[name]}</g>')

    def group_heading(name, label, y):
        return icon(name, y, accent) + text(stats_x + 29, y, label, accent, 19, 650)

    def days_label(n):
        return f"{n} day" + ("" if n == 1 else "s")

    def metric(name, label, value, y):
        return (icon(name, y, muted) + text(stats_x + 29, y, label, muted, 16, 450)
                + text(width - 31, y, value, fg, 16, 650, "end"))

    c.append('<g font-family="system-ui,Segoe UI,Arial,sans-serif" id="activity-summary">')
    c.extend([
        group_heading("stack", "Contribution streaks", 38),
        metric("flame", "Current streak", days_label(current), 66),
        metric("spark", "Longest streak", days_label(longest), 92),
        group_heading("activity", "Daily contributions", 128),
        metric("peak", "Highest in a day", f"{best_day:,}", 156),
        metric("average", "Average per day", f"{average:.2f}", 182),
        icon("calendar", 210, muted),
        text(stats_x + 29, 210, f"{total:,} contributions · {active_days:,} active days", muted, 13, 450),
    ])
    c.append("</g>")

    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
           f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">'
           '<title id="title">3D contribution calendar</title>'
           '<desc id="desc">A rolling calendar of GitHub contributions. Each tile is one day; '
           'green columns rise with contribution count. The summary shows current and longest streaks, peak daily count, average daily contributions, total contributions and active days.</desc>'
           + "".join(c) + "</svg>\n")
    (OUT / f"contribution-landscape-{mode}.svg").write_text(svg, encoding="utf-8")


def refresh_showcase(repos, langs, contributions=None):
    """Refresh the data fields in the hand-designed profile SVG templates."""
    import math
    import re
    def set_text(svg, key, value):
        pattern = r'(<text\b[^>]*\bid="' + re.escape(key) + r'"[^>]*>)[^<]*(</text>)'
        return re.sub(pattern, lambda m: m.group(1) + escape(str(value)) + m.group(2), svg)
    def update(path, fn):
        if path.exists():
            path.write_text(fn(path.read_text(encoding="utf-8")), encoding="utf-8")
    total = sum(langs.values())
    pairs = [(name, count * 100 / total) for name, count in langs.most_common(6)] if total else []
    pairs += [("—", 0)] * (6 - len(pairs))
    peak = max([v for _, v in pairs] + [0.0001])
    points = []
    for i, (_, value) in enumerate(pairs):
        f = (value / peak) ** .45
        angle = i * math.pi / 3
        points.append(f"{200 + 80*f*math.sin(angle):.1f},{151 - 80*f*math.cos(angle):.1f}")
    def radar(svg):
        for i, (name, value) in enumerate(pairs):
            svg = set_text(svg, f"radar-name-{i}", name)
            svg = set_text(svg, f"radar-value-{i}", f"{value:.1f}%")
        return re.sub(r'(<polygon id="radar-shape" points=")[^"]*(")', lambda m: m.group(1) + " ".join(points) + m.group(2), svg)
    def stats(svg):
        vals = [len(repos), sum(r["stargazers_count"] for r in repos), sum(r["forks_count"] for r in repos)]
        if contributions is not None:
            vals.append(contributions)
        for i, v in enumerate(vals):
            svg = set_text(svg, f"number-{i}", v)
        return svg
    lookup = {r["name"].lower(): r for r in repos}
    for mode in THEMES:
        update(OUT / f"language-radar-{mode}.svg", radar)
        update(OUT / f"number-card-{mode}.svg", stats)
        for slug in PROJECTS:
            r = lookup.get(slug.lower())
            label = f'{r["language"] or "Not classified"} · ★ {r["stargazers_count"]} · ⑂ {r["forks_count"]}' if r else "Public metadata unavailable"
            update(OUT / f"showcase-{slug}-{mode}.svg", lambda svg: set_text(svg, "repo-meta", label))


def generate_radars(langs):
    """Draw matching radars for self-assessed skill and technology ratings."""
    import math
    config = json.loads((OUT / "skills.json").read_text(encoding="utf-8"))
    colors = {
        "dark": ("#e6edf3", "#8b949e", "#30363d", "#39d353", "#7ee787"),
        "light": ("#1f2328", "#59636e", "#d0d7de", "#1a7f37", "#2da44e"),
    }
    def draw(name, mode, title, labels, vals, display, footer):
        fg, muted, grid, accent, dot = colors[mode]
        n = len(labels)
        def point(i, r):
            angle = i * 2 * math.pi / n
            return 220 + r * math.sin(angle), 208 - r * math.cos(angle)
        def fmt(p):
            return f"{p[0]:.1f},{p[1]:.1f}"
        def label(x, y, value, color, size, weight=400):
            return text(f"{x:.1f}", f"{y:.1f}", value, color, size, weight, "middle")
        c = [label(220, 23, title, fg, 15, 650)]
        for f in (.25, .5, .75, 1):
            points = " ".join(fmt(point(i, 140*f)) for i in range(n))
            c.append(f'<polygon points="{points}" fill="none" stroke="{grid}" stroke-width="1" opacity=".75"/>')
        for i in range(n):
            x, y = point(i, 140)
            c.append(f'<line x1="220" y1="208" x2="{x:.1f}" y2="{y:.1f}" stroke="{grid}" opacity=".7"/>')
        ps = [point(i, 140*v) for i, v in enumerate(vals)]
        points = " ".join(fmt(p) for p in ps)
        c.append(f'<polygon points="{points}" fill="{accent}" fill-opacity=".19" stroke="{accent}" stroke-width="2" stroke-linejoin="round"/>')
        for x, y in ps:
            c.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.4" fill="{dot}"/>')
        for i in range(n):
            x, y = point(i, 170)
            c.extend([label(x, y-2, labels[i], fg, 12, 500), label(x, y+12, display[i], muted, 10)])
        c.append(label(220, 411, footer, muted, 10))
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="440" height="424" viewBox="0 0 440 424" role="img" aria-label="{escape(title)}">'
               f'<title>{escape(title)}</title><g font-family="system-ui,Segoe UI,Arial,sans-serif">' + "".join(c) + "</g></svg>\n")
        (OUT / f"{name}-{mode}.svg").write_text(svg, encoding="utf-8")
    for mode in colors:
        for name, key in (("skill-radar", "skill_ratings"), ("technology-radar", "technology_ratings")):
            ratings = config[key]
            axes = ratings["axes"]
            draw(name, mode, ratings["title"], [a["label"] for a in axes],
                 [a["value"] / 100 for a in axes], [f'{a["value"]:g}%' for a in axes],
                 ratings["note"])


def main():
    OUT.mkdir(exist_ok=True)
    repos = repositories()
    langs = Counter()
    for r in repos:
        langs.update(api(f'/repos/{quote(USER)}/{quote(r["name"])}/languages'))
    for mode in THEMES:
        overview(mode, repos, langs)
        projects(mode, repos)
    contributions = None
    try:
        data = calendar()
        contributions = data['totalContributions']
        for mode in THEMES:
            isometric(mode, data)
    except Exception as exc:
        print("Contribution calendar refresh unavailable; preserving previous SVGs:", type(exc).__name__, file=sys.stderr)
        print("::warning::Contribution calendar unavailable. Consider configuring a read:user METRICS_TOKEN.")
    refresh_showcase(repos, langs, contributions)
    generate_radars(langs)

if __name__ == "__main__":
    main()
