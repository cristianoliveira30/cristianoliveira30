#!/usr/bin/env python3
"""Draws the "most used languages" card of the profile README (assets/languages-dark.svg and -light.svg).

Self-hosted on purpose: public stats services are often rate-limited or down, and an image that fails to load
looks worse than no chart at all. Runs weekly in GitHub Actions (.github/workflows/languages.yml); standard library only.

How the share is computed (what I actually wrote, not what merely exists):
  - every repository the token can read (own, collaborator, organization), private ones included;
  - each repository weighs by the commits I authored on its default branch in the last 12 months,
    split by that repository's language mix;
  - markup and styling (HTML, Blade templates, CSS, SCSS) and GitHub's misdetections (Hack, Roff) are left out;
  - only percentages are published: no repository name leaves the API.

Private repositories need a personal token (classic, scopes repo + read:org), stored as the STATS_TOKEN secret;
the default Actions token sees nothing private, so the workflow skips the update when the secret is missing.

    GITHUB_TOKEN=$(gh auth token) python scripts/languages.py
"""
import json
import os
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

USER = os.environ.get("PROFILE_USER", "cristianoliveira30")
IGNORE = {"HTML", "Blade", "CSS", "SCSS", "Hack", "Roff"}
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
REPOS_QUERY = """query($id: ID!, $since: GitTimestamp!, $after: String) { viewer { repositories(first: 50, after: $after,
  affiliations: [OWNER, COLLABORATOR, ORGANIZATION_MEMBER], ownerAffiliations: [OWNER, COLLABORATOR, ORGANIZATION_MEMBER]) {
  pageInfo { hasNextPage endCursor }
  nodes { nameWithOwner isFork languages(first: 20) { edges { size node { name } } }
    defaultBranchRef { target { ... on Commit { history(author: {id: $id}, since: $since) { totalCount } } } } } } } }"""


def graphql(query, **variables):
    request = urllib.request.Request(
        "https://api.github.com/graphql", data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        body = json.load(response)
    if body.get("errors"):
        raise SystemExit(f"GitHub API: {body['errors'][0].get('message')}")
    return body["data"]


def shares():
    viewer_id = graphql("{ viewer { id } }")["viewer"]["id"]
    since = (datetime.now(timezone.utc) - timedelta(days=365)).strftime("%Y-%m-%dT%H:%M:%SZ")
    totals, repos, commits, after = {}, 0, 0, None
    while True:
        page = graphql(REPOS_QUERY, id=viewer_id, since=since, after=after)["viewer"]["repositories"]
        for repo in page["nodes"]:
            # the profile repo itself only holds this script; counting it would inflate Python
            if repo["isFork"] or repo["nameWithOwner"].lower() == f"{USER}/{USER}".lower():
                continue
            mine = ((repo["defaultBranchRef"] or {}).get("target") or {}).get("history", {}).get("totalCount", 0)
            langs = {e["node"]["name"]: e["size"] for e in repo["languages"]["edges"] if e["node"]["name"] not in IGNORE}
            size = sum(langs.values())
            if not mine or not size:
                continue
            repos, commits = repos + 1, commits + mine
            for name, value in langs.items():
                totals[name] = totals.get(name, 0) + mine * value / size
        if not page["pageInfo"]["hasNextPage"]:
            break
        after = page["pageInfo"]["endCursor"]
    if not commits:
        raise SystemExit("No commits found: the token probably cannot read the repositories.")
    weight = sum(totals.values())
    ranked = sorted(((name, value / weight) for name, value in totals.items()), key=lambda item: -item[1])
    top, rest = ranked[:TOP], sum(value for _, value in ranked[TOP:])
    if rest >= 0.005:
        top.append(("Other", rest))
    return top, repos, commits


def esc(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def render(items, repos, commits, theme):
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
<desc id="d">{esc(", ".join(f"{n} {v * 100:.1f}%" for n, v in items))}. Weighted by {commits} commits in {repos} repositories, private included, over the last 12 months.</desc>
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
<text x="{width - pad}" y="40" class="sub" text-anchor="end">last 12 months · {commits:,} commits · {repos} repos incl. private · no HTML/CSS</text>
<clipPath id="bar"><rect x="{pad}" y="{bar_y}" width="{inner}" height="{bar_h}" rx="6"/></clipPath>
<rect x="{pad}" y="{bar_y}" width="{inner}" height="{bar_h}" rx="6" fill="{c["track"]}"/>
<g clip-path="url(#bar)">{"".join(segments)}</g>
{"".join(legend)}
</svg>
'''


def main():
    items, repos, commits = shares()
    out = Path(__file__).resolve().parents[1] / "assets"
    out.mkdir(exist_ok=True)
    for theme in THEMES:
        (out / f"languages-{theme}.svg").write_text(render(items, repos, commits, theme), encoding="utf-8")
    print(", ".join(f"{name} {value * 100:.1f}%" for name, value in items), f"({commits} commits, {repos} repos)")


if __name__ == "__main__":
    main()
