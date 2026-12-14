"""Aggregate profile trends from the commit stream already used for GitHub Stats."""
from collections import Counter
from datetime import datetime, timedelta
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


def evolution(rows, width, style, today=None):
    from zoneinfo import ZoneInfo
    from math import ceil
    today = today or datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    changes = Counter()
    for _, day, added, removed in rows:
        changes[day] += added - removed
    month = today.replace(day=1)
    sixth = month
    for _ in range(5):
        sixth = (sixth-timedelta(days=1)).replace(day=1)
    periods = [
        ("Last 7 Days", today-timedelta(days=6)),
        ("Last 30 Days", today-timedelta(days=29)),
        ("Last 6 Months", sixth),
        ("This Year", month.replace(month=1)),
    ]
    small = width == 320
    left, right = (68, 301) if small else (100, 814)
    style += """
    @keyframes period {0% {opacity:1} 25%,100% {opacity:0}}
    @keyframes digit {0% {opacity:1} 20%,100% {opacity:0}}
    @keyframes drain {from {transform:scaleX(1)} to {transform:scaleX(0)}}
    .period {animation: period 20s steps(1,end) infinite}
    .digit {animation: digit 5s steps(1,end) infinite}
    .meter {transform-box:fill-box;transform-origin:left;animation:drain 5s linear infinite}
    @media (prefers-reduced-motion: reduce) {
      .period,.digit,.meter {animation:none}
      .period,.timer {display:none}
      .year {display:inline;opacity:1}
    }"""
    svg = frame(width, 223, "code evolution", "", "added − removed · linear scale", style)
    timer = ET.SubElement(svg, "g", {"class":"timer"})
    _box(timer, right-88, 3, 94, 17, BG)
    _box(timer, right-80, 10, 48, 3, TRACK)
    _box(timer, right-80, 10, 48, 3, GOLD, **{"class":"meter"})
    for i in range(5):
        g = ET.SubElement(timer, "g", {"class":"digit", "opacity":str(int(i==0)),
                                     "style":f"animation-delay:{-((5-i)%5)}s"})
        _label(g, right, 16, f"{5-i}s", GOLD, "end", 12, True)
    desc = []
    for index, (label, start) in enumerate(periods):
        g = ET.SubElement(svg, "g", {"class":"period year" if index==3 else "period",
                          "opacity":str(int(index==0)), "style":f"animation-delay:{-((4-index)%4)*5}s"})
        values = [0]
        span = (today-start).days+1
        # One equally spaced column per calendar day or calendar month.
        def bucket(day):
            return day if index < 2 else day.replace(day=1)
        groups = {bucket(start + timedelta(days=i)): [] for i in range(span)}
        for stamp, change in sorted(changes.items()):
            if start <= stamp.date() <= today and change:
                values.append(values[-1]+change)
                groups[bucket(stamp.date())].append(values[-1])
        desc.append(f"{label}: {values[-1]:+,} lines")
        _label(g, 18 if small else 29, 39, label, GOLD, size=13, bold=True)
        _label(g, right, 39, f"{values[-1]:+,} lines", anchor="end", bold=True)
        # Round tick spacing upward, retaining zero and both signed extremes.
        delta = max(values)-min(values)
        raw = max(1, ceil(delta/5))
        base = 10**(len(str(raw))-1)
        step = next(int(n*base) for n in (1,1.5,2,2.5,3,4,5,6,8,10) if int(n*base)>=raw)
        lo = min(values)//step*step
        hi = max(lo+step,ceil(max(values)/step)*step)
        def x(i):
            return round(left+(i+0.5)*(right-left)/len(groups), 2)
        def y(v):
            return round(167-110*(v-lo)/(hi-lo),2)
        for level in range(lo, hi+1, step):
            _box(g,left,y(level),right-left,1,EDGE if level==0 else TRACK)
            _label(g,left-7,y(level)+4,f"{level:,}",DIM,"end",11 if small else 12)
        path = f"M{left} {y(0)}"
        peaks = []
        for i, (day, balances) in enumerate(groups.items()):
            cx = x(i)
            if index == 0:
                tick = day.strftime("%a")
            elif index == 1:
                tick = ("Now" if day == today else f"-{(today-day).days//7}w"
                        if (today-day).days % 7 == 0 else "")
            else:
                tick = day.strftime("%b")
                if small and len(groups) > 8:
                    tick = tick[0]
            if tick:
                ET.SubElement(g, "path", d=f"M{cx} 57 V171", stroke=EDGE,
                              **{"stroke-dasharray":"2 4"})
                _label(g,cx,187,tick,DIM,"middle",11 if small else 12)
            if balances:
                path += f" H{cx} V{y(balances[-1])}"
                # Preserve intra-period extremes even when changes cancel out.
                peaks.append(f"M{cx} {y(min(balances))} V{y(max(balances))}")
        path += f" H{right}"
        ET.SubElement(g,"path",d=path+f" V{y(0)} H{left} Z",fill=GOLD,opacity=".10")
        ET.SubElement(g,"path",d=" ".join([path,*peaks]),fill="none",stroke=GOLD,
                      **{"stroke-width":"2","stroke-linejoin":"round"})
    svg.find("desc").text = "Additions minus deletions. " + ". ".join(desc)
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
    rows = [(repo, datetime.fromisoformat(day), plus, minus) for repo, day, plus, minus in json.load(sys.stdin)]
    publish(rows, Path(__file__).resolve().parents[1])
