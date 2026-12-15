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
    bg, border, fg, muted, accent, panel = THEMES[mode]
    c = [text(24, 36, "Contribution landscape", fg, 23, 650),
         text(24, 58, f'{data["totalContributions"]} contributions · rolling GitHub calendar', muted, 13)]
    weeks = data["weeks"]
    peak = max((d["contributionCount"] for w in weeks for d in w["contributionDays"]), default=1) or 1
    top, left, right = (("#39d353","#006d32","#26a641") if mode=="dark" else ("#1a7f37","#116329","#2da44e"))
    for i, week in enumerate(weeks):
        for day in sorted(week["contributionDays"], key=lambda d: d["weekday"]):
            j = day["weekday"]
            n = day["contributionCount"]
            x, y = 88+i*12-j*6, 105+i*1.5+j*6
            h = 2+54*(n/peak)**0.55 if n else 1
            a,b = 5.4, 3.0
            c += [poly([(x-a,y-b-h),(x,y-h),(x,y),(x-a,y-b)],left if n else border),
                  poly([(x,y-h),(x+a,y-b-h),(x+a,y-b),(x,y)],right if n else border),
                  poly([(x-a,y-b-h),(x,y-2*b-h),(x+a,y-b-h),(x,y-h)],top if n else panel)]
    c += [text(24, 254, "Height indicates daily activity · no private repository details displayed", muted, 12)]
    save("contribution-landscape", mode, "Isometric GitHub contribution calendar", 780, 272, c)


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
    """Draw matching radars for documented skills and configurable technology ratings."""
    import math
    config = json.loads((OUT / "skills.json").read_text(encoding="utf-8"))
    scope = set(config["scope"])
    axes = config["axes"]
    skill_names = [a["label"] for a in axes]
    counts = [len(set(a["evidence"]) & scope) for a in axes]
    total = sum(langs.values())
    pairs = [(name, count * 100 / total) for name, count in langs.most_common(6)] if total else []
    pairs += [("—", 0)] * (6 - len(pairs))
    peak = max([v for _, v in pairs] + [0.0001])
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
        draw("skill-radar", mode, config["title"], skill_names, [v / len(scope) for v in counts],
             [f"{v}/{len(scope)}" for v in counts], f"Documented use across {len(scope)} projects / internship contexts")
        ratings = config["technology_ratings"]
        tech_axes = ratings["axes"]
        draw("technology-radar", mode, ratings["title"], [a["label"] for a in tech_axes],
             [a["value"] / 100 for a in tech_axes], [f'{a["value"]:g}%' for a in tech_axes],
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
