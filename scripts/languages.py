#!/usr/bin/env python3
"""Draws the "most used languages" card of the profile README (assets/languages-dark.svg and -light.svg).

Self-hosted on purpose: public stats services are often rate-limited or down, and an image that fails to load
looks worse than no chart at all. Runs weekly in GitHub Actions (.github/workflows/languages.yml); standard library only.

How the share is computed:
  - public, non-fork, non-archived repositories of the user, except this profile repository;
  - each repository counts the same (its own language split), so one repo with vendored libraries cannot dominate;
  - markup and styling (HTML, CSS, SCSS) and GitHub's misdetections (Hack, Roff) are left out;
  - Blade (Laravel templates) is counted as PHP.

    GITHUB_TOKEN=... python scripts/languages.py            # token optional locally, raises the API rate limit
"""
import json
import os
import urllib.request
from pathlib import Path

USER = os.environ.get("PROFILE_USER", "cristianoliveira30")
IGNORE = {"HTML", "CSS", "SCSS", "Hack", "Roff"}
MERGE = {"Blade": "PHP"}
TOP = 8
# GitHub Linguist colours, so the chart matches the language dots across GitHub
COLORS = {
    "PHP": "#4F5D95", "TypeScript": "#3178c6", "JavaScript": "#f1e05a", "Vue": "#41b883", "Python": "#3572A5",
    "Go": "#00ADD8", "Astro": "#ff5a03", "Dart": "#00B4AB", "Shell": "#89e051", "Dockerfile": "#384d54",
    "PowerShell": "#012456", "Java": "#b07219", "C#": "#178600", "Kotlin": "#A97BFF", "Rust": "#dea584",
}
OTHER_COLOR = "#8b949e"
THEMES = {
    "dark": {"bg": "#0d1117", "title": "#e6edf3", "text": "#c9d1d9", "muted": "#8b949e", "border": "#30363d", "track": "#21262d"},
    "light": {"bg": "#ffffff", "title": "#1f2328", "text": "#1f2328", "muted": "#59636e", "border": "#d1d9e0", "track": "#eff2f5"},
}


def api(path):
    request = urllib.request.Request(f"https://api.github.com/{path}", headers={"Accept": "application/vnd.github+json"})
    if os.environ.get("GITHUB_TOKEN"):
        request.add_header("Authorization", f"Bearer {os.environ['GITHUB_TOKEN']}")
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def shares():
    totals, counted = {}, 0
    for repo in api(f"users/{USER}/repos?per_page=100&type=owner"):
        # the profile repo itself only holds this script; counting it would inflate Python
        if repo["fork"] or repo["archived"] or repo["name"].lower() == USER.lower():
            continue
        langs = {}
        for name, size in api(f"repos/{USER}/{repo['name']}/languages").items():
            if name not in IGNORE:
                langs[MERGE.get(name, name)] = langs.get(MERGE.get(name, name), 0) + size
        total = sum(langs.values())
        if not total:
            continue
        counted += 1
        for name, size in langs.items():
            totals[name] = totals.get(name, 0) + size / total
    ranked = sorted(((name, value / counted) for name, value in totals.items()), key=lambda item: -item[1])
    top, rest = ranked[:TOP], sum(value for _, value in ranked[TOP:])
    if rest >= 0.005:
        top.append(("Other", rest))
    return top, counted


def esc(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def render(items, repos, theme):
    c = THEMES[theme]
    width, pad, bar_y, bar_h = 820, 28, 74, 12
    cols, row_h, legend_y = 4, 34, 122
    rows = -(-len(items) // cols)
    height = legend_y + rows * row_h + 10
    inner = width - 2 * pad
    segments, x = [], 0.0
    for index, (name, value) in enumerate(items):
        w = inner * value
        color = COLORS.get(name, OTHER_COLOR)
        # each segment grows in turn; the delay makes the bar fill from left to right
        segments.append(
            f'<rect class="seg" style="animation-delay:{index * 90}ms" x="{pad + x:.2f}" y="{bar_y}" width="{max(w - 2, 1):.2f}" '
            f'height="{bar_h}" fill="{color}"/>'
        )
        x += w
    legend = []
    for index, (name, value) in enumerate(items):
        col, row = index % cols, index // cols
        lx, ly = pad + col * (inner / cols), legend_y + row * row_h
        legend.append(
            f'<g class="item" style="animation-delay:{300 + index * 60}ms" transform="translate({lx:.1f},{ly})">'
            f'<circle cx="6" cy="0" r="6" fill="{COLORS.get(name, OTHER_COLOR)}"/>'
            f'<text x="20" y="5" class="name">{esc(name)}</text>'
            f'<text x="{inner / cols - 24:.1f}" y="5" class="pct" text-anchor="end">{value * 100:.1f}%</text></g>'
        )
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="t d">
<title id="t">Most used languages</title>
<desc id="d">{esc(", ".join(f"{n} {v * 100:.1f}%" for n, v in items))}. Share across {repos} public repositories, each counted equally.</desc>
<style>
  text {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans", Helvetica, Arial, sans-serif; }}
  .title {{ fill: {c["title"]}; font-size: 17px; font-weight: 600; }}
  .sub {{ fill: {c["muted"]}; font-size: 12.5px; }}
  .name {{ fill: {c["text"]}; font-size: 14px; }}
  .pct {{ fill: {c["muted"]}; font-size: 13px; font-variant-numeric: tabular-nums; }}
  .seg {{ transform-box: fill-box; transform-origin: left; animation: grow 700ms cubic-bezier(.16,1,.3,1) both; }}
  .item {{ animation: fade 500ms ease both; }}
  @keyframes grow {{ from {{ transform: scaleX(0); }} }}
  @keyframes fade {{ from {{ opacity: 0; }} }}
  @media (prefers-reduced-motion: reduce) {{ .seg, .item {{ animation: none; }} }}
</style>
<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="12" fill="{c["bg"]}" stroke="{c["border"]}"/>
<text x="{pad}" y="40" class="title">Most used languages</text>
<text x="{width - pad}" y="40" class="sub" text-anchor="end">{repos} public repositories · each counted equally · no HTML/CSS</text>
<clipPath id="bar"><rect x="{pad}" y="{bar_y}" width="{inner}" height="{bar_h}" rx="6"/></clipPath>
<rect x="{pad}" y="{bar_y}" width="{inner}" height="{bar_h}" rx="6" fill="{c["track"]}"/>
<g clip-path="url(#bar)">{"".join(segments)}</g>
{"".join(legend)}
</svg>
'''


def main():
    items, repos = shares()
    out = Path(__file__).resolve().parents[1] / "assets"
    out.mkdir(exist_ok=True)
    for theme in THEMES:
        (out / f"languages-{theme}.svg").write_text(render(items, repos, theme), encoding="utf-8")
    print(", ".join(f"{name} {value * 100:.1f}%" for name, value in items), f"({repos} repos)")


if __name__ == "__main__":
    main()
