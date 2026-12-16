"""Draw a hand-drawn style line graph of the last 31 days of GitHub contributions.

Usage:
  GITHUB_TOKEN=... python activity_graph.py <login> [font.ttf] > activity-graph.svg

If a font file is given (and fontTools is installed), it is subset to the
characters used and embedded, since an SVG shown as an image cannot load
external fonts.
"""

import base64
import io
import json
import math
import os
import random
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

DAYS = 31
WIDTH, HEIGHT = 840, 280
PAD_LEFT, PAD_RIGHT, PAD_TOP, PAD_BOTTOM = 52, 28, 58, 40
LINE = "#6E56CF"
TEXT = "#8B949E"
FONT_STACK = "'Hand', 'Comic Sans MS', 'Segoe Print', cursive"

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


class Rough:
    """Sketchy strokes in the spirit of rough.js: wobbly, doubled, slightly off."""

    def __init__(self, seed, roughness=1.0):
        self.rng = random.Random(seed)
        self.r = roughness

    def off(self, amount):
        return self.rng.uniform(-amount, amount) * self.r

    def _stroke(self, x1, y1, x2, y2, wobble):
        length = math.hypot(x2 - x1, y2 - y1)
        bow = min(length * 0.02, 3.0) + wobble
        dx, dy = (x2 - x1), (y2 - y1)
        nx, ny = (-dy / length, dx / length) if length else (0, 0)
        b1, b2 = self.off(bow), self.off(bow)
        t1, t2 = self.rng.uniform(0.2, 0.45), self.rng.uniform(0.55, 0.8)
        sx, sy = x1 + self.off(wobble), y1 + self.off(wobble)
        ex, ey = x2 + self.off(wobble), y2 + self.off(wobble)
        c1 = (x1 + dx * t1 + nx * b1, y1 + dy * t1 + ny * b1)
        c2 = (x1 + dx * t2 + nx * b2, y1 + dy * t2 + ny * b2)
        return (f"M{sx:.1f},{sy:.1f} C{c1[0]:.1f},{c1[1]:.1f} "
                f"{c2[0]:.1f},{c2[1]:.1f} {ex:.1f},{ey:.1f}")

    def line(self, x1, y1, x2, y2, passes=2, wobble=1.2):
        return " ".join(self._stroke(x1, y1, x2, y2, wobble) for _ in range(passes))

    def polyline(self, pts, passes=2, wobble=1.0):
        out = []
        for _ in range(passes):
            jittered = [(x + self.off(wobble), y + self.off(wobble)) for x, y in pts]
            d = [f"M{jittered[0][0]:.1f},{jittered[0][1]:.1f}"]
            for (x1, y1), (x2, y2) in zip(jittered, jittered[1:]):
                dx, dy = x2 - x1, y2 - y1
                length = math.hypot(dx, dy) or 1
                nx, ny = -dy / length, dx / length
                b = self.off(min(length * 0.03, 2.5))
                d.append(f"Q{x1 + dx / 2 + nx * b:.1f},{y1 + dy / 2 + ny * b:.1f} {x2:.1f},{y2:.1f}")
            out.append(" ".join(d))
        return " ".join(out)

    def circle(self, cx, cy, r, points=9):
        start = self.rng.uniform(0, math.tau)
        pts = []
        for i in range(points + 2):  # overshoot so the loop does not quite close
            a = start + math.tau * i / points
            rr = r + self.off(r * 0.18)
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        d = [f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"]
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            d.append(f"Q{x1:.1f},{y1:.1f} {(x1 + x2) / 2:.1f},{(y1 + y2) / 2:.1f}")
        return " ".join(d)

    def hachure(self, poly, gap=7.0, angle=-41.0):
        """Slanted fill lines clipped to a polygon (even-odd)."""
        a = math.radians(angle)
        cos_a, sin_a = math.cos(-a), math.sin(-a)
        rot = [(x * cos_a - y * sin_a, x * sin_a + y * cos_a) for x, y in poly]
        ys = [p[1] for p in rot]
        segs = []
        y = min(ys) + gap / 2
        while y < max(ys):
            xs = []
            for (x1, y1), (x2, y2) in zip(rot, rot[1:] + rot[:1]):
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for xa, xb in zip(xs[::2], xs[1::2]):
                if xb - xa > 2:
                    segs.append(((xa, y), (xb, y)))
            y += gap + self.off(gap * 0.15)
        cos_b, sin_b = math.cos(a), math.sin(a)
        back = lambda p: (p[0] * cos_b - p[1] * sin_b, p[0] * sin_b + p[1] * cos_b)  # noqa: E731
        d = []
        for p, q in segs:
            (x1, y1), (x2, y2) = back(p), back(q)
            d.append(self._stroke(x1, y1, x2, y2, 0.8))
        return " ".join(d)


def embed_font(path, text):
    try:
        from fontTools import subset
        from fontTools.ttLib import TTFont
    except ImportError:
        return ""
    font = TTFont(path)
    options = subset.Options()
    options.flavor = "woff"
    options.layout_features = ["*"]
    sub = subset.Subsetter(options)
    sub.populate(text="".join(sorted(set(text))))
    sub.subset(font)
    buf = io.BytesIO()
    font.flavor = "woff"
    font.save(buf)
    data = base64.b64encode(buf.getvalue()).decode()
    return (f"<style>@font-face{{font-family:'Hand';"
            f"src:url(data:font/woff;base64,{data}) format('woff');}}</style>")


def render(days, font_path=None):
    counts = [d["contributionCount"] for d in days]
    top = nice_max(max(counts) if counts else 0)
    plot_w = WIDTH - PAD_LEFT - PAD_RIGHT
    plot_h = HEIGHT - PAD_TOP - PAD_BOTTOM
    base = PAD_TOP + plot_h
    n = len(days)
    rough = Rough(seed=days[-1]["date"] if days else "empty", roughness=1.8)

    def x(i):
        return PAD_LEFT + (plot_w * i / (n - 1) if n > 1 else plot_w / 2)

    def y(v):
        return base - plot_h * v / top

    texts = []  # (x, y, size, anchor, content)
    texts.append((PAD_LEFT - 6, 32, 22, "start", f"Contributions in the last {n} days"))
    texts.append((WIDTH - PAD_RIGHT, 32, 18, "end", f"total {sum(counts)}"))

    body = []
    for k in range(1, 5):
        gy = y(top * k / 4)
        body.append(f'<path d="{rough.line(PAD_LEFT, gy, WIDTH - PAD_RIGHT, gy, passes=1, wobble=1.5)}" '
                    f'stroke="{TEXT}" stroke-opacity="0.3" stroke-width="1" fill="none" '
                    f'stroke-dasharray="6 5"/>')
    for k in range(5):
        v = top * k / 4
        texts.append((PAD_LEFT - 10, y(v) + 5, 15, "end", f"{v:g}"))
    body.append(f'<path d="{rough.line(PAD_LEFT - 4, base, WIDTH - PAD_RIGHT + 4, base)}" '
                f'stroke="{TEXT}" stroke-opacity="0.8" stroke-width="1.3" fill="none"/>')

    pts = [(x(i), y(c)) for i, c in enumerate(counts)]
    area = [(pts[0][0], base)] + pts + [(pts[-1][0], base)]
    body.append(f'<path d="{rough.hachure(area)}" stroke="{LINE}" stroke-opacity="0.45" '
                f'stroke-width="1.1" fill="none" stroke-linecap="round"/>')
    body.append(f'<path d="{rough.polyline(pts)}" stroke="{LINE}" stroke-width="2.2" fill="none" '
                f'stroke-linejoin="round" stroke-linecap="round"/>')
    for (px, py), d in zip(pts, days):
        body.append(f'<path d="{rough.circle(px, py, 3.6)}" stroke="{LINE}" stroke-width="1.6" '
                    f'fill="{LINE}" fill-opacity="0.35"><title>{d["date"]}: '
                    f'{d["contributionCount"]}</title></path>')
    for i, d in enumerate(days):
        if i % 5 == 0 or i == n - 1:
            texts.append((x(i), HEIGHT - 12, 15, "middle", f"{int(d['date'][5:7])}/{int(d['date'][8:10])}"))

    style = embed_font(font_path, "".join(t[4] for t in texts)) if font_path else ""
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}" font-family="{FONT_STACK}">',
    ]
    if style:
        out.append(style)
    out.extend(body)
    for tx, ty, size, anchor, content in texts:
        out.append(f'<text x="{tx:.1f}" y="{ty:.1f}" fill="{TEXT}" font-size="{size}" '
                   f'text-anchor="{anchor}">{content}</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main():
    login = sys.argv[1]
    font_path = sys.argv[2] if len(sys.argv) > 2 else None
    token = os.environ["GITHUB_TOKEN"]
    sys.stdout.write(render(fetch(login, token), font_path))


if __name__ == "__main__":
    main()
