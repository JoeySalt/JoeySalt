#!/usr/bin/env python3
"""Generate the GitHub stats cards shown on the profile README.

Writes assets/stats-{light,dark}.svg and assets/languages-{light,dark}.svg.
Standard library only. Needs GH_TOKEN (the workflow's GITHUB_TOKEN is enough)
and GH_LOGIN (the account to report on).
"""

import datetime as dt
import json
import os
import pathlib
import urllib.request
from html import escape

LOGIN = os.environ.get("GH_LOGIN", "JoeySalt")
TOKEN = os.environ["GH_TOKEN"]
OUT = pathlib.Path(__file__).resolve().parents[2] / "assets"

# Markup, styling and build files say little about what someone writes, and
# they tend to dominate byte counts, so they are left out of the language card.
SKIP_LANGS = {
    "HTML", "CSS", "SCSS", "Sass", "Less", "Blade", "Twig", "Hack",
    "Shell", "PowerShell", "Batchfile", "Dockerfile", "Makefile", "Procfile",
}
MAX_LANGS = 6

THEMES = {
    "light": dict(bg="#ffffff", border="#d0d7de", text="#1f2328", muted="#59636e",
                  accent="#0e7c86", track="#eaeef2"),
    "dark": dict(bg="#0d1117", border="#30363d", text="#e6edf3", muted="#9198a1",
                 accent="#39c5cf", track="#21262d"),
}
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"


def gql(query, **variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "User-Agent": "profile-stats-cards"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = json.load(resp)
    if body.get("errors"):
        raise SystemExit(f"GraphQL error: {body['errors']}")
    return body["data"]


def fetch_repos():
    repos, cursor = [], None
    while True:
        data = gql(
            """query($login: String!, $after: String) {
              user(login: $login) {
                repositories(first: 100, after: $after, ownerAffiliations: OWNER,
                             isFork: false, privacy: PUBLIC) {
                  pageInfo { hasNextPage endCursor }
                  nodes {
                    stargazerCount
                    languages(first: 20, orderBy: {field: SIZE, direction: DESC}) {
                      edges { size node { name color } }
                    }
                  }
                }
              }
            }""",
            login=LOGIN, after=cursor,
        )["user"]["repositories"]
        repos += data["nodes"]
        if not data["pageInfo"]["hasNextPage"]:
            return repos
        cursor = data["pageInfo"]["endCursor"]


def fetch_contributions():
    """Per-year totals plus every calendar day since the account was created."""
    years = gql(
        """query($login: String!) {
          user(login: $login) { contributionsCollection { contributionYears } }
        }""",
        login=LOGIN,
    )["user"]["contributionsCollection"]["contributionYears"]

    this_year = dt.date.today().year
    totals = dict(commits=0, prs=0, issues=0, reviews=0, contributions=0)
    commits_this_year = 0
    days = {}
    for year in years:
        c = gql(
            """query($login: String!, $from: DateTime!, $to: DateTime!) {
              user(login: $login) {
                contributionsCollection(from: $from, to: $to) {
                  totalCommitContributions
                  totalPullRequestContributions
                  totalIssueContributions
                  totalPullRequestReviewContributions
                  restrictedContributionsCount
                  contributionCalendar {
                    weeks { contributionDays { date contributionCount } }
                  }
                }
              }
            }""",
            login=LOGIN, **{"from": f"{year}-01-01T00:00:00Z", "to": f"{year}-12-31T23:59:59Z"},
        )["user"]["contributionsCollection"]
        totals["commits"] += c["totalCommitContributions"]
        totals["prs"] += c["totalPullRequestContributions"]
        totals["issues"] += c["totalIssueContributions"]
        totals["reviews"] += c["totalPullRequestReviewContributions"]
        if year == this_year:
            commits_this_year = c["totalCommitContributions"]
        for week in c["contributionCalendar"]["weeks"]:
            for day in week["contributionDays"]:
                days[day["date"]] = day["contributionCount"]
    totals["contributions"] = sum(days.values())
    return totals, commits_this_year, days


def streaks(days):
    today = dt.date.today()
    dates = sorted(dt.date.fromisoformat(d) for d, n in days.items() if n > 0)
    longest = run = 0
    prev = None
    for d in dates:
        run = run + 1 if prev and (d - prev).days == 1 else 1
        longest = max(longest, run)
        prev = d
    # A streak is still alive if the last active day is today or yesterday.
    current = run if prev and (today - prev).days <= 1 else 0
    return current, longest


def card(width, height, title, body, t):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">
  <title>{escape(title)}</title>
  <style>
    text {{ font-family: {FONT}; fill: {t['text']}; }}
    .title {{ font-size: 15px; font-weight: 600; }}
    .label {{ font-size: 13px; fill: {t['muted']}; }}
    .value {{ font-size: 13px; font-weight: 600; }}
    .big {{ font-size: 30px; font-weight: 700; fill: {t['accent']}; }}
    .small {{ font-size: 11.5px; fill: {t['muted']}; }}
  </style>
  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" fill="{t['bg']}" stroke="{t['border']}"/>
  <text x="22" y="34" class="title">{escape(title)}</text>
{body}
</svg>
"""


# Small 16px outline icons (Octicons-style paths, drawn inline so the SVG has no dependencies).
ICONS = {
    "activity": "M6 2a.75.75 0 0 1 .7.48L10 11.1l1.3-3.02A.75.75 0 0 1 12 7.6h3.25a.75.75 0 0 1 0 1.5h-2.76l-1.8 4.2a.75.75 0 0 1-1.39-.04L6 4.65 4.7 7.92A.75.75 0 0 1 4 8.4H.75a.75.75 0 0 1 0-1.5h2.74l1.81-4.42A.75.75 0 0 1 6 2Z",
    "commit": "M11.93 8.5a4 4 0 0 1-7.86 0H.75a.75.75 0 0 1 0-1.5h3.32a4 4 0 0 1 7.86 0h3.32a.75.75 0 0 1 0 1.5Zm-1.43-.75a2.5 2.5 0 1 0-5 0 2.5 2.5 0 0 0 5 0Z",
    "pr": "M1.5 3.25a2.25 2.25 0 1 1 3 2.12v5.26a2.25 2.25 0 1 1-1.5 0V5.37A2.25 2.25 0 0 1 1.5 3.25Zm5.68-.53 1.5-1.5a.75.75 0 0 1 1.06 1.06l-.22.22h1.73A2.25 2.25 0 0 1 13.5 4.75v5.88a2.25 2.25 0 1 1-1.5 0V4.75a.75.75 0 0 0-.75-.75H9.52l.22.22a.75.75 0 1 1-1.06 1.06l-1.5-1.5a.75.75 0 0 1 0-1.06ZM3.75 12a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5Zm9 0a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5Zm-9-9.5a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5Z",
    "issue": "M8 9.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3ZM8 0a8 8 0 1 1 0 16A8 8 0 0 1 8 0ZM1.5 8a6.5 6.5 0 1 0 13 0 6.5 6.5 0 0 0-13 0Z",
    "star": "M8 .25a.75.75 0 0 1 .67.42l1.88 3.8 4.2.61a.75.75 0 0 1 .41 1.28l-3.04 2.96.72 4.18a.75.75 0 0 1-1.09.79L8 12.33l-3.75 1.97a.75.75 0 0 1-1.09-.79l.72-4.18L.84 6.37a.75.75 0 0 1 .41-1.28l4.2-.61L7.33.67A.75.75 0 0 1 8 .25Zm0 2.45L6.62 5.5a.75.75 0 0 1-.57.4l-3.1.46 2.25 2.19a.75.75 0 0 1 .21.66l-.53 3.09 2.77-1.46a.75.75 0 0 1 .7 0l2.77 1.46-.53-3.09a.75.75 0 0 1 .21-.66l2.25-2.19-3.1-.45a.75.75 0 0 1-.57-.41L8 2.7Z",
}


def stats_svg(totals, commits_this_year, stars, current, longest, t):
    rows = [
        ("activity", "Total contributions", totals["contributions"]),
        ("commit", f"Commits in {dt.date.today().year}", commits_this_year),
        ("pr", "Pull requests", totals["prs"]),
        ("issue", "Issues opened", totals["issues"]),
        ("star", "Stars earned", stars),
    ]
    parts = []
    for i, (icon, label, value) in enumerate(rows):
        y = 64 + i * 25
        parts.append(
            f'  <g transform="translate(22 {y - 12})"><path d="{ICONS[icon]}" fill="{t["accent"]}"/></g>\n'
            f'  <text x="46" y="{y}" class="label">{escape(label)}</text>\n'
            f'  <text x="248" y="{y}" class="value" text-anchor="end">{value:,}</text>'
        )
    # Streak panel on the right.
    headline, sub = (current, "day streak") if current else (longest, "day longest streak")
    parts.append(
        f'  <line x1="276" y1="52" x2="276" y2="168" stroke="{t["border"]}"/>\n'
        f'  <text x="338" y="104" class="big" text-anchor="middle">{headline}</text>\n'
        f'  <text x="338" y="126" class="small" text-anchor="middle">{sub}</text>\n'
        f'  <text x="338" y="152" class="small" text-anchor="middle">best: {longest} days</text>'
        if current else
        f'  <line x1="276" y1="52" x2="276" y2="168" stroke="{t["border"]}"/>\n'
        f'  <text x="338" y="112" class="big" text-anchor="middle">{headline}</text>\n'
        f'  <text x="338" y="134" class="small" text-anchor="middle">{sub}</text>'
    )
    return card(400, 190, f"{LOGIN}'s GitHub stats", "\n".join(parts), t)


def languages_svg(repos, t):
    sizes, colors = {}, {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            if name in SKIP_LANGS:
                continue
            sizes[name] = sizes.get(name, 0) + edge["size"]
            colors[name] = edge["node"]["color"] or "#8b949e"
    top = sorted(sizes.items(), key=lambda kv: kv[1], reverse=True)[:MAX_LANGS]
    total = sum(size for _, size in top) or 1

    parts = [f'  <clipPath id="bar"><rect x="22" y="52" width="356" height="8" rx="4"/></clipPath>',
             f'  <rect x="22" y="52" width="356" height="8" rx="4" fill="{t["track"]}"/>',
             '  <g clip-path="url(#bar)">']
    x = 22.0
    for name, size in top:
        w = 356 * size / total
        parts.append(f'    <rect x="{x:.2f}" y="52" width="{w + 0.5:.2f}" height="8" fill="{colors[name]}"/>')
        x += w
    parts.append("  </g>")
    for i, (name, size) in enumerate(top):
        col, row = i % 2, i // 2
        x, y = 22 + col * 180, 92 + row * 30
        parts.append(
            f'  <circle cx="{x + 5}" cy="{y - 4}" r="5" fill="{colors[name]}"/>\n'
            f'  <text x="{x + 17}" y="{y}" class="value">{escape(name)}</text>\n'
            f'  <text x="{x + 150}" y="{y}" class="label" text-anchor="end">{100 * size / total:.1f}%</text>'
        )
    if not top:
        parts.append('  <text x="22" y="100" class="label">No public code yet.</text>')
    return card(400, 190, "Most used languages", "\n".join(parts), t)


def main():
    repos = fetch_repos()
    totals, commits_this_year, days = fetch_contributions()
    stars = sum(r["stargazerCount"] for r in repos)
    current, longest = streaks(days)

    OUT.mkdir(exist_ok=True)
    for name, t in THEMES.items():
        (OUT / f"stats-{name}.svg").write_text(
            stats_svg(totals, commits_this_year, stars, current, longest, t))
        (OUT / f"languages-{name}.svg").write_text(languages_svg(repos, t))
    print(f"contributions={totals['contributions']} commits_{dt.date.today().year}={commits_this_year} "
          f"stars={stars} streak={current} longest={longest} repos={len(repos)}")


if __name__ == "__main__":
    main()
