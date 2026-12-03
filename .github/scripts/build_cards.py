"""Build the profile stat cards (stats, languages, activity) as animated SVGs.

Runs in GitHub Actions with GITHUB_TOKEN; writes to dist/.
Usage: python build_cards.py <username> [--sample]
"""
import json
import os
import sys
import urllib.request
from datetime import date, timedelta
from html import escape

NAVY, NAVY2, GOLD, RED, TEXT, MUTED = "#0b1d3a", "#122a52", "#ffd76a", "#e85d4f", "#e6edf3", "#8b949e"
FONT = "'Segoe UI', Ubuntu, 'Helvetica Neue', Arial, sans-serif"

QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, first: 100) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def fetch(login):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as r:
        payload = json.load(r)
    if "errors" in payload:
        raise SystemExit(payload["errors"])
    return payload["data"]["user"]


def sample():
    import random
    random.seed(4)
    start = date.today() - timedelta(days=364)
    days = [{"date": (start + timedelta(d)).isoformat(), "contributionCount": random.choice([0, 0, 1, 2, 3, 5, 8])} for d in range(365)]
    weeks = [{"contributionDays": days[i:i + 7]} for i in range(0, 365, 7)]
    langs = [("Python", "#3572A5", 900), ("C++", "#f34b7d", 300), ("JavaScript", "#f1e05a", 250), ("HTML", "#e34c26", 200), ("CSS", "#563d7c", 90), ("Shell", "#89e051", 40)]
    return {
        "followers": {"totalCount": 12},
        "repositories": {"totalCount": 7, "nodes": [{"stargazerCount": 2, "languages": {"edges": [{"size": s, "node": {"name": n, "color": c}} for n, c, s in langs]}}]},
        "contributionsCollection": {"totalCommitContributions": 180, "contributionCalendar": {"totalContributions": sum(d["contributionCount"] for d in days), "weeks": weeks}},
    }


def streaks(days):
    counts = [d["contributionCount"] for d in days]
    longest = run = 0
    for c in counts:
        run = run + 1 if c else 0
        longest = max(longest, run)
    current = 0
    i = len(counts) - 1
    if i >= 0 and counts[i] == 0:  # today not done yet doesn't break the streak
        i -= 1
    while i >= 0 and counts[i]:
        current += 1
        i -= 1
    return current, longest


def frame(w, h, title, body):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(title)}">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{NAVY}"/><stop offset="1" stop-color="{NAVY2}"/></linearGradient>
    <style>
      text {{ font-family: {FONT}; }}
      .in {{ opacity: 0; animation: in .6s ease-out forwards; }}
      @keyframes in {{ from {{ opacity: 0; transform: translateY(6px); }} to {{ opacity: 1; transform: none; }} }}
    </style>
  </defs>
  <rect width="{w}" height="{h}" rx="12" fill="url(#bg)" stroke="{GOLD}" stroke-opacity=".25"/>
  <text x="24" y="38" font-size="18" font-weight="700" fill="{GOLD}">{escape(title)}</text>
{body}
</svg>
"""


def stats_card(u, current, longest):
    cal = u["contributionsCollection"]
    stars = sum(n["stargazerCount"] for n in u["repositories"]["nodes"])
    rows = [
        ("Contributions (last year)", cal["contributionCalendar"]["totalContributions"]),
        ("Commits (last year)", cal["totalCommitContributions"]),
        ("Public repos", u["repositories"]["totalCount"]),
        ("Stars earned", stars),
        ("Longest streak", f"{longest} day{'' if longest == 1 else 's'}"),
    ]
    body = []
    for i, (k, v) in enumerate(rows):
        y = 74 + i * 26
        body.append(f'  <g class="in" style="animation-delay:{0.15 * i + .2:.2f}s"><circle cx="30" cy="{y - 5}" r="4" fill="{RED}"/>'
                    f'<text x="44" y="{y}" font-size="14" fill="{TEXT}">{k}</text>'
                    f'<text x="300" y="{y}" font-size="14" font-weight="700" fill="{TEXT}" text-anchor="end">{v}</text></g>')
    # streak ring
    c = 2 * 3.14159 * 46
    body.append(f"""  <g transform="translate(400 112)">
    <circle r="46" fill="none" stroke="{GOLD}" stroke-opacity=".15" stroke-width="8"/>
    <circle r="46" fill="none" stroke="{GOLD}" stroke-width="8" stroke-linecap="round" transform="rotate(-90)" stroke-dasharray="{c:.1f}" stroke-dashoffset="{c:.1f}">
      <animate attributeName="stroke-dashoffset" from="{c:.1f}" to="0" dur="1.4s" begin=".3s" fill="freeze"/>
    </circle>
    <text y="8" text-anchor="middle" font-size="28" font-weight="800" fill="{TEXT}">{current}</text>
    <text y="72" text-anchor="middle" font-size="12" fill="{GOLD}" letter-spacing="1">CURRENT STREAK</text>
  </g>""")
    return frame(495, 210, "Bounty stats", "\n".join(body))


def languages_card(u):
    totals = {}
    for repo in u["repositories"]["nodes"]:
        for e in repo["languages"]["edges"]:
            name, color = e["node"]["name"], e["node"]["color"] or MUTED
            size, _ = totals.get(name, (0, color))
            totals[name] = (size + e["size"], color)
    top = sorted(totals.items(), key=lambda kv: -kv[1][0])[:6]
    whole = sum(s for _, (s, _) in top) or 1
    body = []
    for i, (name, (size, color)) in enumerate(top):
        pct = size / whole * 100
        y = 66 + i * 23
        width = 150 * pct / 100
        body.append(f'  <g class="in" style="animation-delay:{0.12 * i + .2:.2f}s">'
                    f'<text x="24" y="{y + 9}" font-size="13" fill="{TEXT}">{escape(name)}</text>'
                    f'<rect x="120" y="{y}" width="150" height="10" rx="5" fill="{TEXT}" fill-opacity=".08"/>'
                    f'<rect x="120" y="{y}" width="0" height="10" rx="5" fill="{color}">'
                    f'<animate attributeName="width" from="0" to="{width:.1f}" dur="1s" begin="{0.12 * i + .3:.2f}s" fill="freeze"/></rect>'
                    f'<text x="326" y="{y + 9}" font-size="12" fill="{MUTED}" text-anchor="end">{pct:.1f}%</text></g>')
    if not top:
        body.append(f'  <text x="24" y="90" font-size="13" fill="{MUTED}">No language data yet</text>')
    return frame(350, 210, "Arsenal — top languages", "\n".join(body))


def activity_card(days):
    last = days[-31:]
    w, h, left, right, top, bottom = 900, 260, 50, 34, 60, 40
    pw, ph = w - left - right, h - top - bottom
    peak = max([d["contributionCount"] for d in last] + [1])
    pts = [(left + i * pw / (len(last) - 1), top + ph - d["contributionCount"] / peak * ph) for i, d in enumerate(last)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    area = f"{left},{top + ph} {line} {left + pw},{top + ph}"
    length = sum(((pts[i + 1][0] - pts[i][0]) ** 2 + (pts[i + 1][1] - pts[i][1]) ** 2) ** .5 for i in range(len(pts) - 1))
    grid = "\n".join(f'  <line x1="{left}" x2="{left + pw}" y1="{top + ph * k / 4:.1f}" y2="{top + ph * k / 4:.1f}" stroke="{TEXT}" stroke-opacity=".07"/>'
                     f'<text x="{left - 10}" y="{top + ph * k / 4 + 4:.1f}" font-size="11" fill="{MUTED}" text-anchor="end">{round(peak * (4 - k) / 4)}</text>' for k in range(5))
    labels = "\n".join(f'  <text x="{pts[i][0]:.1f}" y="{h - 14}" font-size="11" fill="{MUTED}" text-anchor="middle">{last[i]["date"][5:]}</text>' for i in range(0, len(last), 5))
    dots = "\n".join(f'  <circle cx="{x:.1f}" cy="{y:.1f}" r="0" fill="{RED}"><animate attributeName="r" from="0" to="3.5" dur=".3s" begin="{1.6 + i * .03:.2f}s" fill="freeze"/></circle>' for i, (x, y) in enumerate(pts))
    body = f"""  <defs><linearGradient id="fill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{GOLD}" stop-opacity=".35"/><stop offset="1" stop-color="{GOLD}" stop-opacity="0"/></linearGradient></defs>
{grid}
  <polygon points="{area}" fill="url(#fill)" opacity="0"><animate attributeName="opacity" from="0" to="1" dur="1s" begin="1s" fill="freeze"/></polygon>
  <polyline points="{line}" fill="none" stroke="{GOLD}" stroke-width="2.5" stroke-linejoin="round" stroke-dasharray="{length:.0f}" stroke-dashoffset="{length:.0f}">
    <animate attributeName="stroke-dashoffset" from="{length:.0f}" to="0" dur="1.8s" begin=".2s" fill="freeze"/>
  </polyline>
{dots}
{labels}"""
    return frame(w, h, "Logbook — contributions, last 31 days", body)


def main():
    login = sys.argv[1]
    u = sample() if "--sample" in sys.argv else fetch(login)
    days = [d for w in u["contributionsCollection"]["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    current, longest = streaks(days)
    os.makedirs("dist", exist_ok=True)
    for name, svg in [("stats.svg", stats_card(u, current, longest)), ("languages.svg", languages_card(u)), ("activity.svg", activity_card(days))]:
        with open(os.path.join("dist", name), "w", encoding="utf-8") as f:
            f.write(svg)
        print("wrote dist/" + name)


if __name__ == "__main__":
    main()
