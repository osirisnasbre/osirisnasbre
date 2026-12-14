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
    green, red = "#3fb950", "#ff6464"
    style += """
    @media (prefers-color-scheme: light) {
      [fill="#3fb950"] {fill:#137333} [stroke="#3fb950"] {stroke:#137333}
      [fill="#ff6464"] {fill:#cf222e} [stroke="#ff6464"] {stroke:#cf222e}
    }"""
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
    order = (0, 2, 3) if small else (0, 1, 2, 3)
    count = len(order)
    seconds = 10
    left, right = (68, 301) if small else (100, 814)
    style += """
    @keyframes period {0%% {opacity:1} %g%%,100%% {opacity:0}}
    @keyframes digit {0%% {opacity:1} %g%%,100%% {opacity:0}}
    @keyframes drain {from {transform:scaleX(1)} to {transform:scaleX(0)}}
    .period {animation: period %ds steps(1,end) infinite}
    .digit {animation: digit %ds steps(1,end) infinite}
    .meter {transform-box:fill-box;transform-origin:left;animation:drain %ds linear infinite}
    @media (prefers-reduced-motion: reduce) {
      .period,.digit,.meter {animation:none}
      .period,.timer {display:none}
      .year {display:inline;opacity:1}
    }""" % (100/count, 100/seconds, count*seconds, seconds, seconds)
    svg = frame(width, 251 if small else 223, "code evolution", "", "lines per day or month · linear scale", style)
    timer = ET.SubElement(svg, "g", {"class":"timer"})
    _box(timer, right-88, 3, 94, 17, BG)
    _box(timer, right-80, 10, 48, 3, TRACK)
    _box(timer, right-80, 10, 48, 3, GOLD, **{"class":"meter"})
    for i in range(seconds):
        g = ET.SubElement(timer, "g", {"class":"digit", "opacity":str(int(i==0)),
                                     "style":f"animation-delay:{-((seconds-i)%seconds)}s"})
        _label(g, right, 16, f"{seconds-i}s", GOLD, "end", 12, True)
    desc = []
    for slot, index in enumerate(order):
        label, start = periods[index]
        g = ET.SubElement(svg, "g", {"class":"period year" if index==3 else "period",
                          "opacity":str(int(index==0)), "style":f"animation-delay:{-((count-slot)%count)*seconds}s"})
        span = (today-start).days+1
        # One equally spaced column per calendar day or calendar month.
        def bucket(day):
            return day if index < 2 else day.replace(day=1)
        groups = {bucket(start + timedelta(days=i)): [0, 0] for i in range(span)}
        for _, stamp, added, removed in rows:
            if start <= stamp.date() <= today:
                pair = groups[bucket(stamp.date())]
                pair[0] += added
                pair[1] += removed
        desc.append(f"{label}: " + ", ".join(
            f"{day:%a %d %b} +{a} −{r}" if index < 2 else f"{day:%b} +{a} −{r}"
            for day, (a, r) in groups.items()))
        _label(g, 18 if small else 29, 39, label, GOLD, size=13, bold=True)
        for series, (color, text) in enumerate(((green, "Added"), (red, "Removed"))):
            sign = "-" if series else "+"
            total = sum(pair[series] for pair in groups.values())
            pos = 85 + 150*series if small else right - 210*(1-series)
            line = 55 if small else 39
            _label(g, pos, line, f"{sign} {text}", color, "middle" if small else "end", 12, True)
            if small:
                _label(g, pos, 70, f"(total: {sign}{total:,})", "#818b98", "middle", 11)
                continue
            ET.SubElement(g[-1], "tspan", fill="#818b98", **{"font-weight":"400", "font-size":"11"}).text = f" (total: {sign}{total:,})"
        if small:
            g = ET.SubElement(g, "g", transform="translate(0 28)")
        peak = max(max(pair) for pair in groups.values())
        raw = max(1, ceil(peak/5))
        base = 10**(len(str(raw))-1)
        step = next(int(n*base) for n in (1,1.5,2,2.5,3,4,5,6,8,10) if int(n*base)>=raw)
        lo = 0
        hi = max(step,ceil(peak/step)*step)
        def x(i):
            return round(left+(i+0.5)*(right-left)/len(groups), 2)
        def y(v):
            return round(167-110*(v-lo)/(hi-lo),2)
        for level in range(lo, hi+1, step):
            _box(g,left,y(level),right-left,1,EDGE if level==0 else TRACK)
            _label(g,left-7,y(level)+4,f"{level:,}",DIM,"end",11 if small else 12)
        for i, day in enumerate(groups):
            cx = x(i)
            if index == 0:
                tick = day.strftime("%a")
            elif index == 1:
                tick = f"{day:%b} {day.day}"
            else:
                tick = day.strftime("%b")
                if small and len(groups) > 8:
                    tick = tick[0]
            if tick:
                ET.SubElement(g, "path", d=f"M{cx} 57 V171", stroke=EDGE,
                              **{"stroke-dasharray":"2 4"})
                if index != 1:
                    _label(g,cx,187,tick,DIM,"middle",11 if small else 12)
                else:
                    _label(g,cx,182,day.strftime("%b"),DIM,"middle",10)
                    _label(g,cx,196,str(day.day),size=12,anchor="middle")
        for series, color in enumerate((green, red)):
            points = [(x(i), y(pair[series])) for i, pair in enumerate(groups.values())]
            if len(points) == 1:
                points = [(left, points[0][1]), (right, points[0][1])]
            path = "M" + " L".join(f"{cx} {cy}" for cx,cy in points)
            ET.SubElement(g,"path",d=path,fill="none",stroke=color,
                          **{"stroke-width":"2","stroke-linejoin":"round",
                             "stroke-linecap":"round"})
    svg.find("desc").text = "Lines added and removed. " + ". ".join(desc)
    return svg


def static_charts(chart, assets):
    """Freeze each desktop period without the auto timer or animation."""
    from copy import deepcopy
    folder = assets / "periods"
    folder.mkdir(exist_ok=True)
    for key, group in zip(("7d", "30d", "6m", "year"), chart.findall("g")[1:], strict=True):
        output = deepcopy(chart)
        for g in output.findall("g"):
            output.remove(g)
        output.find("style").text = chart.findtext("style").split("@keyframes")[0].rstrip()
        chosen = deepcopy(group)
        chosen.attrib.clear()
        output.append(chosen)
        output.find("desc").text = chosen.findtext("text") + " · lines added and removed"
        ET.indent(output)
        (folder / (key + ".svg")).write_text(ET.tostring(output, encoding="unicode") + "\n")


def publish(rows, root):
    assets = root / "assets"
    style = ET.parse(assets / "profile-commit-hours-full-axis.svg").getroot().findtext("{*}style")
    counts = category_counts(rows)
    for folder, width in ((assets, 850), (assets/"mobile", 320)):
        folder.mkdir(exist_ok=True)
        for name, chart in (("activity-category", lines_by_category(counts, width, style)),
                            ("code-evolution-totals", evolution(rows, width, style))):
            if width == 850 and name == "code-evolution-totals":
                static_charts(chart, assets)
            ET.indent(chart)
            (folder / (name+".svg")).write_text(ET.tostring(chart, encoding="unicode")+"\n")


if __name__ == "__main__":
    # Optional replay of a local JSON stream for layout tests.
    import json
    rows = [(repo, datetime.fromisoformat(day), plus, minus) for repo, day, plus, minus in json.load(sys.stdin)]
    publish(rows, Path(__file__).resolve().parents[1])
