"""Add narrow-screen artwork to the two generated repository sections."""
from hashlib import sha256
from html import escape
from pathlib import Path
import re
import textwrap
from xml.etree import ElementTree as ET

MEDIA = "(max-width: 767px)"
IMAGES = re.compile(r'<img [^>]*src="\./assets/(projects|category-rows)/([\w-]+\.svg)(?:\?[^"]*)?"[^>]*>')
FOLDER = Path("assets/mobile/projects")


def _lines(label, limit):
    return textwrap.wrap(label, limit, break_on_hyphens=False,
                         max_lines=2, placeholder="…") or [label]


def _card(svg, width):
    """Reflow the existing public card. Preserve rank, visibility and both metrics."""
    tag, rank, name, metric, extra = svg.findall("{*}text")
    title = svg.findtext("{*}title")
    label = title.split(" · ")[0]
    # First column has a shorter heading and can get considerably narrower.
    small = width == 120
    height = 138 if small else 120
    body = [f'<rect class="border" x=".5" y=".5" width="{width-1}" height="{height-1}" rx="7" fill="none"/>',
            f'<text class="secondary" x="9" y="19" font-size="13">{escape(tag.text.split()[0])}</text>',
            f'<text class="secondary" x="{width-9}" y="19" text-anchor="end" font-size="13">{escape(rank.text)}</text>']
    lines = textwrap.wrap(label, 12 if small else 19, max_lines=3 if small else 2,
                          break_on_hyphens=False, placeholder="…")
    for i, line in enumerate(lines):
        body.append(f'<text class="name" x="9" y="{41+i*17}" font-size="14" font-weight="bold">{escape(line)}</text>')
    body.append(f'<text class="primary" x="9" y="{height-34}" font-size="14">{escape(metric.text)}</text>')
    detail = escape(extra.text or "")
    for span in extra:
        detail += f'<tspan class="{span.attrib["class"]}">{escape(span.text)}</tspan>{escape(span.tail or "")}'
    body.append(f'<text class="secondary" x="9" y="{height-12}" font-size="13">{detail}</text>')
    return _svg(svg, width, height, "".join(body))


def _svg(src, w, h, content):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
            f'<title>{escape(src.findtext("{*}title"))}</title><style>{src.findtext("{*}style")}</style>'
            f'{content}</svg>\n')


def _tile(svg, width, heading):
    # Retain the generated project's icon and light/dark palette.
    group = svg.find("{*}g")
    for old in group.findall("{*}text"):
        group.remove(old)
    if not heading:
        group.find("{*}rect").set("width", str(width-6))
    x = 41 if heading else 33
    lines = _lines(svg.findtext("{*}title"), (width-x-13)//8)
    for i, line in enumerate(lines):
        ET.SubElement(group, "text", x=str(x), y=str(28 if len(lines)==1 else 20+16*i),
                      style="font-size:14px").text = line
    icon = ET.tostring(group, encoding="unicode").replace("ns0:", "").replace(' xmlns:ns0="http://www.w3.org/2000/svg"', '')
    return _svg(svg, width, 64, f'<rect class="band" x="0" y="4" width="{width}" height="56" rx="8"/>'+icon)


def render(root: Path):
    """Run after projects/render.py. Only replace generated sections and owned files."""
    path = root / "README.md"
    original = text = path.read_text()
    assets = {}
    for part in ("rankings", "directory"):
        start, end = f"<!-- {part}:start -->", f"<!-- {part}:end -->"
        before, body = text.split(start)
        body, after = body.split(end)
        body = re.sub(r'<picture><source media="\(max-width: 767px\)" [^>]+>(<img [^>]+>)</picture>', r'\1', body)
        if part == "rankings":
            # GitHub scrolls wide tables within the README. Avoid breaking a title
            # into four tiny words and shrinking its illustration to match.
            body = body.replace('<th width="33%">', '<th width="33%" nowrap>')
        rows = []
        for row in body.split("\n"):
            count = len(IMAGES.findall(row))
            def adapt(match):
                directory, name = match.groups()
                src = ET.parse(root / "assets" / directory / name).getroot()
                if part == "rankings":
                    w = 120 if name.startswith("stars-") else 190
                    data, size = _card(src, w), str(w)
                else:
                    first = match.start() == IMAGES.search(row).start()
                    wide = first and count % 2 == 1
                    data = _tile(src, 340 if wide else 170, first)
                    size = "100%" if wide else "50%"
                ET.fromstring(data)
                dest = FOLDER / name
                assets[dest] = data
                version = sha256(data.encode()).hexdigest()[:12]
                return (f'<picture><source media="{MEDIA}" width="{size}" '
                        f'srcset="./{dest}?v={version}">{match.group()}</picture>')
            rows.append(IMAGES.sub(adapt, row))
        text = before + start + "\n".join(rows) + end + after
    folder = root / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    for file, data in assets.items():
        if not (root/file).exists() or (root/file).read_text() != data:
            (root/file).write_text(data)
    if text != original:
        path.write_text(text)
    for old in folder.glob("*.svg"):
        if old.relative_to(root) not in assets:
            old.unlink()
