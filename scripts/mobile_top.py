"""Reflow the current desktop profile cards into narrow, self-contained SVGs."""
from pathlib import Path
from textwrap import wrap
from xml.etree import ElementTree as ET


def _card(source):
    for node in source.iter():
        node.tag = node.tag.rsplit('}', 1)[-1]
    bio, contacts, stats = source.findall('g')
    first = contacts.findall('text')[1]
    dim, label, _, value = [part.get('fill') for part in first]
    if dim == "#616e7f":
        for part in stats.iter("tspan"):
            if part.get("fill") == dim and part.text and part.text.strip(". "):
                part.set("fill", "#94a3b8")
    ink = bio.find('text').get('fill')
    card = ET.Element('svg', xmlns='http://www.w3.org/2000/svg', width='320',
                      **{'font-family': 'monospace', 'font-size': '14', 'xml:space': 'preserve'})
    card.extend([source.find('title'), source.find('desc')])
    bg = ET.SubElement(card, 'rect', width='320', rx='10', fill=source.find('rect').get('fill'))
    # The cat fills the right half of a 620 by 298 two-column desktop image.
    frame = ET.SubElement(card, 'svg', x='58', y='6', width='204', height='195',
                          viewBox='310 7 300 287', overflow='hidden')
    frame.append(source.find('image'))
    y = 219

    def text(x, content, color, **opts):
        el = ET.SubElement(card, 'text', x=str(x), y=str(y), fill=color, **opts)
        el.text = content
        return el

    def heading(group):
        nonlocal y
        name = group.find('text').text
        text(12, name, ink, **{'font-weight': 'bold'})
        ET.SubElement(card, 'path', d=f'M{22 + len(name)*9} {y-5}H308', stroke=dim,
                      **{'stroke-dasharray': '6 2'})
        y += 24

    heading(bio)
    paragraphs = []
    for line in bio.findall('text')[1:]:
        if len(line) > 1:
            paragraphs.append(line[-1].text)
        else:
            paragraphs[-1] += ' ' + line[-1].text
    for paragraph in paragraphs:
        text(12, '.', dim)
        for line in wrap(paragraph, 33):
            text(28, line, value)
            y += 19
        y += 6
    led = source.find('svg')
    led.attrib.update(x='36', y=str(y-6), width='248', height='46')
    card.append(led)
    y += 68

    def metric(parts):
        nonlocal y
        name, number = parts[0].text, parts[2].text
        suffix = parts[3:]
        extra = ''.join(p.text or '' for p in suffix)
        split = len(name + number + extra) > 30
        dots = 31 - len(name + number) - (0 if split else len(extra))
        text(12, '.', dim)
        text(28, name, label)
        if dots > 1:
            text(28 + (len(name)+1)*8.5, '.' * (dots-1), dim)
        end = text(307, number, value, **{'text-anchor': 'end'})
        if split:
            y += 19
            end = text(307, '', ink, **{'text-anchor': 'end'})
        end.extend(suffix)
        y += 22

    for group in (contacts, stats):
        heading(group)
        for row in group.findall('text')[1:]:
            fields = list(row)[1:]
            divider = next((i for i, part in enumerate(fields) if part.text == ' | '), None)
            metric(fields[:divider])
            if divider is not None:
                metric(fields[divider + 1:])
        y += 10
    card.set('height', str(y-10))
    bg.set('height', str(y-10))
    card.set('viewBox', f'0 0 320 {y-10}')
    return ET.tostring(card, encoding='utf-8') + b'\n'


def render(root: Path):
    destination = root / 'assets' / 'mobile'
    destination.mkdir(parents=True, exist_ok=True)
    for theme in ('dark', 'light'):
        source = ET.parse(root / f'profile-card-v19-{theme}.svg').getroot()
        (destination / f'top-{theme}.svg').write_bytes(_card(source))
