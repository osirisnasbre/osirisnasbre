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


def _tile(svg, heading, total):
    """One full-width link per row, with a distinct heading for every group."""
    label = svg.findtext("{*}title")
    if heading:
        group = svg.find("{*}g")
        for old in group.findall("{*}text"):
            group.remove(old)
        for path in group.findall("{*}path"):
            path.set("stroke", "currentColor")
            path.set("style", "fill:none")
            path.set("class", "accent")
        icon = ET.tostring(group, encoding="unicode").replace("ns0:", "").replace(
            ' xmlns:ns0="http://www.w3.org/2000/svg"', '')
        body = (
            '<rect class="band" y="8" width="320" height="48" rx="10"/>'
            + icon +
            f'<text x="54" y="38" style="font-size:17px">{escape(label)}</text>'
            '<rect class="accent" x="274" y="20" width="32" height="24" rx="12" opacity=".14"/>'
            f'<text class="accent" x="290" y="37" text-anchor="middle">{total}</text>'
        )
        return _svg(svg, 320, 58, body)

    lines = _lines(label, 30)
    date = svg.findtext('{*}g/{*}text[@class="date"]')
    height = (44 if len(lines) == 1 else 62) + (16 if date else 0)
    mid = height // 2
    body = [
        f'<rect x="8" y="2" width="304" height="{height-4}" rx="8"/>',
        f'<path transform="translate(13 {mid-23})" d="M7 30a2 2 0 0 1 0-4h10V15H7a2 2 0 0 0-2 2v11m2 2h1m6 0h3v-4M10 28v4l1-1 1 1v-4" stroke-width="1.5" stroke-linejoin="round" fill="none"/>',
        f'<path d="M291 {mid-5}l5 5-5 5" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" fill="none"/>',
    ]
    for i, line in enumerate(lines):
        body.append(f'<text x="43" y="{27+i*18}" style="font-size:15px">{escape(line)}</text>')
    if date:
        body.append(f'<text x="43" y="{height-14}" class="date" style="font-size:13px">{escape(date)}</text>')
    return _svg(svg, 320, height, "".join(body))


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
                    data = _tile(src, first, count - 1)
                    size = "100%"
                ET.fromstring(data)
                dest = FOLDER / (name if part == "rankings" else "row-" + name)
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
