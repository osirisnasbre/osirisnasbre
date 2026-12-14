"""Render both views from the existing deduplicated commit stream."""
from xml.etree import ElementTree
from city_month import render as skyline
from rainbow_year import render as calendar


def render_views(root, daily, today, stats):
    folder = root / "assets" / "commit-views"
    folder.mkdir(exist_ok=True)
    for name, render in (("calendar", calendar), ("skyline", skyline)):
        for device in ("desktop", "mobile"):
            for tone in ("light", "dark"):
                data = render(daily, today, tone == "light", device == "mobile")
                if name == "calendar":
                    data = add_radar(data, daily, today, stats, tone == "light", device == "mobile")
                ElementTree.fromstring(data)
                (folder / f"{name}-{device}-{tone}.svg").write_text(data, encoding="utf-8")


def activity(graphql, today, timezone):
    from datetime import datetime, time, timedelta
    start = datetime.combine(today - timedelta(days=364), time.min, timezone)
    query = """query($start:DateTime!, $end:DateTime!) {
      viewer { contributionsCollection(from:$start,to:$end) {
        totalIssueContributions totalPullRequestContributions
        totalPullRequestReviewContributions totalRepositoryContributions
      }}
    }"""
    result = graphql(query, start=start.isoformat(), end=datetime.now(timezone).isoformat())
    counts = result["viewer"]["contributionsCollection"]
    return [counts["total" + key + "Contributions"] for key in
            ("Issue", "PullRequest", "PullRequestReview", "Repository")]


def add_radar(svg, daily, today, stats, light, mobile):
    from datetime import timedelta
    from math import pi, sin, cos, log10
    since = today - timedelta(days=364)
    values = [sum(n for d, n in daily.items() if since <= d <= today), *stats]
    names = ("Commit", "Issue", "PullReq", "Review", "Repo")
    ink, edge, accent = (("#242f3e", "#a6b3c1", "#076dcc") if light else
                         ("#e6edf3", "#465567", "#50dfef"))
    cx, cy, radius = (850, 214, 144) if mobile else (899, 231, 152)
    def point(i, factor):
        angle = 2 * pi * i / 5
        return cx + radius * sin(angle) * factor, cy - radius * cos(angle) * factor
    def polygon(levels):
        return " ".join("%.1f,%.1f" % point(i, f) for i, f in enumerate(levels))
    parts = [f'<g font-family="monospace" text-anchor="middle" fill="{ink}">']
    levels = max(3, len(str(max(values))))
    for j in range(1, levels+1):
        parts.append(f'<polygon points="{polygon([j/levels]*5)}" fill="none" stroke="{edge}" stroke-width="1.5"/>')
    for i in range(5):
        x,y = point(i,1)
        parts.append(f'<path d="M{cx} {cy}L{x:.1f} {y:.1f}" stroke="{edge}" stroke-dasharray="5 5"/>')
    scores = [min(1, log10(1+n)/levels) for n in values]
    parts.append(f'<polygon points="{polygon(scores)}" fill="{accent}" fill-opacity=".24" stroke="{accent}" stroke-width="4"/>')
    for i,(name,val) in enumerate(zip(names,values)):
        x,y = point(i,scores[i])
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="{accent}"/>')
        x,y = point(i,1.27)
        anchor = ("middle","start","start","end","end")[i]
        parts.append(f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" font-size="{36 if mobile else 22}">{name}'
                     f'<tspan x="{x:.1f}" dy="1.1em" fill="{accent}" font-weight="bold">{val:,}</tspan></text>')
    parts.append(f'<text x="44" y="817" text-anchor="start" font-size="{36 if mobile else 22}">{since:%b %d, %Y} – {today:%b %d, %Y}</text></g>')
    return svg.removesuffix("</svg>") + "".join(parts) + "</svg>"
