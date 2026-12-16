"""Draw a line graph of the last 31 days of GitHub contributions as SVG.

Usage: GITHUB_TOKEN=... python activity_graph.py <login> > activity-graph.svg
"""

import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

DAYS = 31
WIDTH, HEIGHT = 840, 260
PAD_LEFT, PAD_RIGHT, PAD_TOP, PAD_BOTTOM = 48, 24, 48, 36
LINE = "#6E56CF"
TEXT = "#8B949E"
GRID = "#8B949E"

QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def fetch(login, token):
    to = datetime.now(timezone.utc)
    frm = to - timedelta(days=DAYS)
    body = json.dumps({
        "query": QUERY,
        "variables": {"login": login, "from": frm.isoformat(), "to": to.isoformat()},
    }).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as resp:
        data = json.load(resp)
    if "errors" in data:
        raise SystemExit(f"GraphQL error: {data['errors']}")
    weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    days = [d for w in weeks for d in w["contributionDays"]]
    days.sort(key=lambda d: d["date"])
    return days[-DAYS:]


def nice_max(n):
    """Smallest 4 * step >= n, with step in 1, 2, 5, 10, 20, 50, ..."""
    magnitude = 1
    while True:
        for m in (1, 2, 5):
            if 4 * m * magnitude >= n:
                return 4 * m * magnitude
        magnitude *= 10


def render(days):
    counts = [d["contributionCount"] for d in days]
    top = nice_max(max(counts) if counts else 0)
    plot_w = WIDTH - PAD_LEFT - PAD_RIGHT
    plot_h = HEIGHT - PAD_TOP - PAD_BOTTOM
    n = len(days)

    def x(i):
        return PAD_LEFT + (plot_w * i / (n - 1) if n > 1 else plot_w / 2)

    def y(v):
        return PAD_TOP + plot_h - plot_h * v / top

    pts = [(x(i), y(c)) for i, c in enumerate(counts)]
    line = " ".join(f"{px:.1f},{py:.1f}" for px, py in pts)
    base = PAD_TOP + plot_h
    area = f"{pts[0][0]:.1f},{base} {line} {pts[-1][0]:.1f},{base}"

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}" font-family="-apple-system, Segoe UI, Helvetica, Arial, sans-serif">',
        f'<text x="{PAD_LEFT}" y="26" fill="{TEXT}" font-size="15" font-weight="600">'
        f"Contributions in the last {n} days</text>",
        f'<text x="{WIDTH - PAD_RIGHT}" y="26" fill="{TEXT}" font-size="13" text-anchor="end">'
        f"total {sum(counts)}</text>",
    ]
    for k in range(5):
        v = top * k / 4
        gy = y(v)
        out.append(f'<line x1="{PAD_LEFT}" x2="{WIDTH - PAD_RIGHT}" y1="{gy:.1f}" y2="{gy:.1f}" '
                   f'stroke="{GRID}" stroke-opacity="0.25" stroke-width="1"/>')
        out.append(f'<text x="{PAD_LEFT - 8}" y="{gy + 4:.1f}" fill="{TEXT}" font-size="11" '
                   f'text-anchor="end">{v:g}</text>')
    out.append(f'<polygon points="{area}" fill="{LINE}" fill-opacity="0.15"/>')
    out.append(f'<polyline points="{line}" fill="none" stroke="{LINE}" stroke-width="2.5" '
               f'stroke-linejoin="round" stroke-linecap="round"/>')
    for (px, py), d in zip(pts, days):
        out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3" fill="{LINE}">'
                   f'<title>{d["date"]}: {d["contributionCount"]}</title></circle>')
    for i, d in enumerate(days):
        if i % 5 == 0 or i == n - 1:
            month, day = d["date"][5:7], d["date"][8:10]
            out.append(f'<text x="{x(i):.1f}" y="{HEIGHT - 12}" fill="{TEXT}" font-size="11" '
                       f'text-anchor="middle">{int(month)}/{int(day)}</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main():
    login = sys.argv[1]
    token = os.environ["GITHUB_TOKEN"]
    sys.stdout.write(render(fetch(login, token)))


if __name__ == "__main__":
    main()
