"""Aggregate profile trends from the commit stream already used for GitHub Stats."""
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

from mobile_stats import _box, _label, BG, DIM, EDGE, GOLD, TRACK

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "projects"))
import catalog


def category_counts(rows):
    # Use the most specific public board when a project belongs to multiple boards.
    # A matching source and its showcase share the same category.
    boards = list(catalog.projects())
    if not boards:
        raise RuntimeError("Public project categories unavailable")
    assignments = {}
    for number, name, members in sorted(boards, key=lambda b: (len(b[2]), b[0])):
        for slug in members:
            for key in (slug, slug.removesuffix("-showcase")):
                assignments.setdefault(f"{catalog.OWNER}/{key}", name)
        if name == "GitHub":
            assignments[f"{catalog.OWNER}/{catalog.OWNER}"] = name
    counts = Counter()
    for repo, _, added, removed in rows:
        counts[assignments.get(repo, "Other")] += added - removed
    return counts


def frame(width, height, title, description, footer, style):
    small = width == 320
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", width=str(width),
                     height=str(height), viewBox=f"0 0 {width} {height}", role="img",
                     **{"font-family": "monospace", "aria-labelledby": "title desc"})
    ET.SubElement(svg, "title", id="title").text = title.capitalize()
    ET.SubElement(svg, "desc", id="desc").text = description
    ET.SubElement(svg, "style").text = style
    margin = 3.5 if small else 9.5
    x = 18 if small else 29
    _box(svg, 0, 0, width, height, BG)
    _box(svg, margin, 11, width-2*margin, height-24, "none", rx="4", stroke=EDGE)
    _box(svg, x-7, 3, 14+len(title)*8.6, 16, BG)
    _label(svg, x, 16, title, GOLD, size=14 if small else 13, bold=True)
    right = width-x+2
    _box(svg, right-8-len(footer)*7.9, height-21, 15+len(footer)*7.9, 17, BG)
    _label(svg, right, height-9, footer, DIM, "end", 12 if small else 13)
    return svg


def lines_by_category(counts, width, style):
    small = width == 320
    total = sum(counts.values())
    scale = max(1, sum(map(abs, counts.values())))
    items = sorted(counts.items(), key=lambda c: (c[0] == "Other", -c[1], c[0]))
    desc = "Added minus removed lines by primary project category. " + ", ".join(
        f"{label}: {value:,}" for label, value in items)
    step = 37 if small else 22
    svg = frame(width, 48+step*len(items), "lines by category", desc,
                f"{total:,} lines · all time", style)
    for index, (name, count) in enumerate(items):
        y = 41 + index*step
        x, w, h = (16, 288, 7) if small else (360, 344, 10)
        _label(svg, 16 if small else 29, y, name if len(name) <= 20 else name[:19]+"…",
               size=12 if small else 13)
        _label(svg, 235 if small else 325, y, f"{count:,} lines", DIM, "end", 12 if small else 13)
        _label(svg, width-(16 if small else 29), y, f"{count/scale:.2%}", DIM, "end", 12 if small else 13)
        top = y+6 if small else y-9
        _box(svg, x, top, w, h, TRACK)
        _box(svg, x, top, round(w*abs(count)/scale, 2), h, GOLD if count >= 0 else "#ef5350")
    return svg


def evolution(rows, width, style):
    changes = Counter()
    for _, day, added, removed in rows:
        changes[day] += added - removed
    first, last = min(changes), max(changes)
    start = max(first - timedelta(days=1), last - timedelta(days=365))
    span = (last-start).days
    balance = sum(v for day, v in changes.items() if day <= start)
    values = [balance]
    for i in range(1, span+1):
        values.append(values[-1] + changes[start+timedelta(days=i)])
    small = width == 320
    desc = (f"Cumulative additions minus deletions from authored commits. "
            f"{start:%b %Y} to {last:%b %Y}. Line balance: {values[-1]:,}.")
    levels = [0, 1000, 10000, 50000, 100000, 200000, 300000]
    if min(values) < 0:
        levels.insert(0, min(values))
    if max(values) > levels[-1]:
        levels.append(100000*((max(values)+99999)//100000))
    bottom = 53 + 19*(len(levels)-1)
    svg = frame(width, bottom+56, "code evolution", desc, "added − removed · nonlinear scale", style)
    _label(svg, width-(16 if small else 29), 34, f"Line balance: {values[-1]:,}", GOLD, "end", 13, True)
    left, right = (65, 300) if small else (100, 814)
    for i, level in enumerate(levels):
        y = bottom-19*i
        _box(svg, left, y, right-left, 1, TRACK)
        _label(svg, left-7, y+4, f"{level:,}", DIM, "end", 11 if small else 12)

    def point(i):
        v = values[i]
        for j, (lo, hi) in enumerate(zip(levels, levels[1:])):
            if v <= hi:
                return (round(left+i*(right-left)/span, 2),
                        round(bottom-19*(j+(v-lo)/(hi-lo)), 2))

    path = "M" + " L".join(f"{x} {y}" for x, y in map(point, range(span+1)))
    baseline = bottom-19*levels.index(0)
    ET.SubElement(svg, "path", d=path+f" V{baseline} H{left} Z", fill=GOLD, opacity=".10")
    ET.SubElement(svg, "path", d=path, fill="none", stroke=GOLD,
                  **{"stroke-width": "2", "stroke-linejoin": "round"})
    months = {}
    for i in range(span+1):
        day = start + timedelta(days=i)
        months.setdefault(day.replace(day=1), []).append(i)
    previous = -100
    for month, indices in months.items():
        x = (point(indices[0])[0]+point(indices[-1])[0])/2
        if x-previous >= 34:
            _label(svg, x, bottom+20, month.strftime("%b"), DIM, "middle", 12)
            previous = x
    return svg


def publish(rows, root):
    assets = root / "assets"
    style = ET.parse(assets / "profile-commit-hours-full-axis.svg").getroot().findtext("{*}style")
    counts = category_counts(rows)
    for folder, width in ((assets, 850), (assets/"mobile", 320)):
        folder.mkdir(exist_ok=True)
        for name, chart in (("activity-category", lines_by_category(counts, width, style)),
                            ("evolution", evolution(rows, width, style))):
            ET.indent(chart)
            (folder / (name+".svg")).write_text(ET.tostring(chart, encoding="unicode")+"\n")


if __name__ == "__main__":
    # Optional replay of a local JSON stream for layout tests.
    import json
    rows = [(repo, date.fromisoformat(day), plus, minus) for repo, day, plus, minus in json.load(sys.stdin)]
    publish(rows, Path(__file__).resolve().parents[1])
