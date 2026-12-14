"""Add narrow-screen artwork to the repository directory."""
from hashlib import sha256
from html import escape
from pathlib import Path
import re
import textwrap
from xml.etree import ElementTree as ET

MEDIA = "(max-width: 767px)"
IMAGES = re.compile(r'<img [^>]*src="\./assets/category-rows/([\w-]+\.svg)(?:\?[^"]*)?"[^>]*>')
FOLDER = Path("assets/mobile/projects")


def _lines(label, limit):
    return textwrap.wrap(label, limit, break_on_hyphens=False,
                         max_lines=2, placeholder="…") or [label]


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
    start, end = "<!-- directory:start -->", "<!-- directory:end -->"
    before, body = text.split(start)
    body, after = body.split(end)
    body = re.sub(r'<picture><source media="\(max-width: 767px\)" [^>]+>(<img [^>]+>)</picture>', r'\1', body)
    rows = []
    for row in body.split("\n"):
        count = len(IMAGES.findall(row))
        def adapt(match):
            name = match.group(1)
            src = ET.parse(root / "assets" / "category-rows" / name).getroot()
            data = _tile(src, match.start() == IMAGES.search(row).start(), count - 1)
            ET.fromstring(data)
            dest = FOLDER / ("row-" + name)
            assets[dest] = data
            version = sha256(data.encode()).hexdigest()[:12]
            return (f'<picture><source media="{MEDIA}" width="100%" '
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
    # Retain legacy cards if the ranking refresh failed this cycle.
    pattern = "row-*.svg" if "assets/mobile/projects/stars-" in text else "*.svg"
    for old in folder.glob(pattern):
        if old.relative_to(root) not in assets:
            old.unlink()
