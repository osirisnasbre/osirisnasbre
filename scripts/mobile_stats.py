"""Reflow the five published stats for narrow displays without querying GitHub."""
from pathlib import Path
import xml.etree.ElementTree as ET

GOLD = "#ffba18"
TEXT = "#c9d1d9"
DIM = "#a9b3be"
BG = "#0d1117"
EDGE = "#30363d"
TRACK = "#262e39"


def _box(parent, x, y, width, height, color, **attrs):
    return ET.SubElement(parent, "rect", x=str(x), y=str(y), width=str(width),
                         height=str(height), fill=color, **attrs)


def _label(parent, x, y, value, color=TEXT, anchor="start", size=13, bold=False):
    item = ET.SubElement(parent, "text", x=str(x), y=str(y), fill=color,
                         **{"text-anchor": anchor, "font-size": str(size)})
    if bold:
        item.set("font-weight", "700")
    item.text = value


def _frame(source, heading, height, footer=None):
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", width="320",
                     height=str(height), viewBox=f"0 0 320 {height}", role="img",
                     **{"font-family": "monospace", "aria-labelledby": "title desc"})
    ET.SubElement(svg, "style").text = source.findtext("{*}style")
    ET.SubElement(svg, "title", id="title").text = source.findtext("{*}title")
    ET.SubElement(svg, "desc", id="desc").text = source.findtext("{*}desc") or " ".join(
        node.text for node in source.findall(".//{*}text"))
    _box(svg, 0, 0, 320, height, BG)
    _box(svg, 3.5, 11.5, 313, height - 23, "none", rx="5", stroke=EDGE)
    _box(svg, 12, 3, 12 + 8.6 * len(heading), 17, BG)
    _label(svg, 18, 16, heading, GOLD, size=14, bold=True)
    if footer:
        _box(svg, 302 - len(footer) * 7.4, height - 20, 8 + len(footer) * 7.4, 18, BG)
        _label(svg, 304, height - 7, footer, DIM, "end", 12)
    return svg


def _languages(source, labels):
    rects = source.findall(".//{*}g/{*}rect")
    bars = rects[1::2]
    if not bars or len(labels) != 2 + 2 * len(bars):
        raise ValueError("Unexpected language chart layout")
    svg = _frame(source, labels[0], 53 + 22 * len(bars), labels[-1])
    longest = max(len(s) for s in labels[1:-1:2])
    left = min(175, max(110, 24 + longest * 8))
    width = 244 - left
    for i, bar in enumerate(bars):
        name, percentage = labels[1 + 2*i:3 + 2*i]
        y = 40 + i * 22
        _label(svg, 16, y, name, size=min(13, (left - 22) / (len(name) * .61)))
        _box(svg, left, y - 5, width, 1, EDGE)
        _box(svg, left, y - 10, round(width * float(bar.get("width")) / float(rects[2*i].get("width")), 2),
             11, bar.get("fill"), **{"class": f"language-{i}"})
        _label(svg, 304, y, percentage, DIM, "end")
    return svg


def _distribution(source, labels):
    rows = labels[1:]
    if len(rows) not in (12, 21):
        raise ValueError("Unexpected commit distribution layout")
    svg = _frame(source, labels[0], 40 + 38 * (len(rows) // 3))
    for i in range(0, len(rows), 3):
        name, commits, percentage = rows[i:i+3]
        y = 40 + 38 * (i // 3)
        _label(svg, 16, y, name)
        _label(svg, 236, y, commits, DIM, "end", 12)
        _label(svg, 304, y, percentage, TEXT, "end")
        _box(svg, 16, y + 7, 288, 7, TRACK)
        _box(svg, 16, y + 7, round(2.88 * float(percentage.rstrip("%")), 2), 7, GOLD)
    return svg


def _bars(source, labels):
    bars = [node for node in source.findall(".//{*}rect") if node.find("{*}title") is not None]
    weekly = len(bars) == 7
    if (len(bars), len(labels)) not in ((7, 23), (24, 10)):
        raise ValueError("Unexpected bar chart layout")
    svg = _frame(source, labels[0], 197 if weekly else 169, labels[-1])
    peak = max(float(bar.get("height")) for bar in bars)
    width, step = (16, 42) if weekly else (9, 12)
    for index, bar in enumerate(bars):
        x = (26 if weekly else 17.5) + step * index
        h = round(88 * float(bar.get("height")) / peak, 2) if bar.get("fill") == GOLD else 2
        base = 126 if weekly else 116
        rect = _box(svg, x, base - h, width, h, bar.get("fill"), opacity=bar.get("opacity"))
        ET.SubElement(rect, "title").text = bar.findtext("{*}title")
        if weekly:
            day, count, share = labels[1 + index*3:4 + index*3]
            center = x + width/2
            _label(svg, center, base - h - 6, count, TEXT, "middle", min(12, 60 / len(count)), True)
            _label(svg, center, 144, day[:3], DIM, "middle", 12)
            percent = float(share.rstrip("%"))
            _label(svg, center, 160, f"{percent:.1f}%", DIM, "middle", 11)
        elif index % 3 == 0:
            _label(svg, x + 4.5, 136, labels[1 + index//3], DIM, "middle", 12)
    return svg


def _streak(source, labels):
    if len(labels) != 19:
        raise ValueError("Unexpected streak layout")
    svg = _frame(source, labels[0], 300)
    _box(svg, 159.5, 29, 1, 245, EDGE)
    for y in (106, 195):
        _box(svg, 16, y, 288, 1, EDGE)
    for i in range(6):
        x, y = 82 + 156 * (i % 2), 42 + 89 * (i // 2)
        name, value, detail = labels[1+3*i:4+3*i]
        if name == "Commits per Active Day":
            name = "Commits/active day"
        _label(svg, x, y, name, TEXT, "middle", min(13, 232 / len(name)))
        _label(svg, x, y + 26, value, GOLD, "middle", min(21, 218 / len(value)), True)
        _label(svg, x, y + 46, detail, DIM, "middle", min(11, 232 / len(detail)))
    return svg


def render(root: Path) -> None:
    """Read the latest desktop charts after their normal refresh."""
    assets = root / "assets"
    dest = assets / "mobile"
    dest.mkdir(exist_ok=True)
    charts = {
        "profile-languages-contiguous.svg": _languages,
        "profile-commit-hours-full-axis.svg": _bars,
        "profile-commit-distribution.svg": _distribution,
        "profile-weekday-totals.svg": _bars,
        "profile-streak-grid.svg": _streak,
    }
    output = {}
    for filename, layout in charts.items():
        source = ET.parse(assets / filename).getroot()
        labels = [node.text for node in source.findall(".//{*}text")]
        svg = layout(source, labels)
        ET.indent(svg)
        output[filename] = ET.tostring(svg, encoding="unicode") + "\n"
    for filename, content in output.items():
        (dest / filename).write_text(content, encoding="utf-8")
    _medium_charts(assets, [*charts, "activity-category.svg", "code-evolution-totals.svg"])


def _medium_charts(assets, names):
    """Space the narrow charts across a wider column and retain all four desktop periods."""
    dest = assets / "mobile" / "medium"
    dest.mkdir(exist_ok=True)
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    width = 540
    for name in names:
        evolution = name == "code-evolution-totals.svg"
        folder = assets if evolution else assets / "mobile"
        svg = ET.parse(folder / name).getroot()
        ratio = width / int(svg.get("width"))
        svg.set("width", str(width))
        svg.set("viewBox", f"0 0 {width} {svg.get('height')}")
        for item in svg.iter():
            for key in ("x", "width"):
                if item is not svg and key in item.attrib:
                    item.set(key, str(round(float(item.get(key)) * ratio, 2)))
        # Resize the solid masks beneath heading and footer independently of the plot.
        for mask, text in zip(svg, list(svg)[1:]):
            if mask.get("fill") != BG or not mask.tag.endswith("}rect") or not text.tag.endswith("}text"):
                continue
            span = len(text.text) * float(text.get("font-size")) * .61 + 16
            start = float(text.get("x")) - (span - 8 if text.get("text-anchor") == "end" else 8)
            mask.set("x", str(round(start, 2)))
            mask.set("width", str(round(span, 2)))
        if evolution:
            timer = svg.find("{*}g[@class='timer']")
            for rect in timer.findall("{*}rect"):
                if rect.get("fill") == BG:
                    rect.set("width", "72")
                rect.set("x", str(round(float(rect.get("x")) - 9, 2)))
            for line in svg.findall(".//{*}path"):
                line.set("transform", f"scale({ratio} 1)")
                line.set("vector-effect", "non-scaling-stroke")
            for group in svg.findall("{*}g"):
                if "period" not in group.get("class", ""):
                    continue
                _, added, removed, *_ = group.findall("{*}text")
                added.set("x", "316")
                removed.set("x", "520")
                # Month labels span a run of consecutive dates. Retain all day numbers.
                previous = None
                for tick in group.findall("{*}text"):
                    if tick.get("y") == "182":
                        if tick.text == previous:
                            group.remove(tick)
                        else:
                            previous = tick.text
                    elif tick.get("y") == "196":
                        tick.set("font-size", "11")
        ET.indent(svg)
        (dest / name).write_text(ET.tostring(svg, encoding="unicode") + "\n", encoding="utf-8")
