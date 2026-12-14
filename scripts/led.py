"""Add a timestamp to the existing 3-pixel-pitch scrolling LED strip."""

from xml.etree import ElementTree as ET

# Each hex digit encodes one row of a four-column glyph.
FONT = dict(zip("0123456789", (
    "6999996", "2622227", "691248f", "e11611e", "1359f11",
    "f88e11e", "688e996", "f112244", "6996996", "6997116")))
FONT.update({
    " ": "0000000", ":": "0020020", "L": "888888f",
    "M": "9ff9999", "T": "7222222", "W": "9999ff9", "F": "f88e888",
    "S": "788611e", "J": "1111196", "A": "699f999", "O": "6999996",
    "N": "9ddbb99", "D": "e99999e", "a": "0061797", "b": "88e999e",
    "c": "0078887", "d": "1179997", "e": "0069f87", "g": "007997116",
    "h": "88e9999", "i": "2022222", "l": "6222227", "n": "00e9999",
    "o": "0069996", "p": "00e999e88", "r": "00bc888", "s": "007861e",
    "t": "044e443", "u": "0099997", "v": "0099952", "y": "009997116",
})


def pixels(text):
    points = []
    cursor = 0
    for char in text:
        glyph = FONT[char]
        dots = [(x, y) for y, row in enumerate(glyph) for x in range(4)
                if int(row, 16) & (8 >> x)]
        if not dots:
            cursor += 2
            continue
        left = min(x for x, _ in dots)
        points.extend((cursor + x - left, y) for x, y in dots)
        cursor += max(x for x, _ in dots) - left + 2
    width = cursor - 1
    if width > 79:
        raise ValueError(text)
    dx = (79 - width) // 2
    dy = (8 - max(y for _, y in points)) // 2
    return ''.join(f'M{3*(x+dx)} {3*(y+dy)}h2v2h-2z' for x, y in points)


def render(template, stamp):
    day = ('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')[stamp.weekday()]
    month = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()[stamp.month - 1]
    clock = f'Last update {stamp:%H:%M}'
    date = f'{day} {stamp.day} {month} {stamp.year}'
    root = ET.fromstring(template)
    for node in root.iter():
        node.tag = node.tag.split('}')[-1]
    root.set('aria-label', f'{root.get("aria-label")}. {clock}, {date}, America/Sao_Paulo')
    strip = root.find('svg')
    scroll = strip.find('image/animateTransform')
    # All three animations share one clock. The original text clears at 10.30s.
    cycle = 16.5
    scroll.set('dur', f'{cycle}s')
    scroll.set('keyTimes', f'0;{10.3/cycle:.9f};1')
    for label, start, stop in ((clock, 10.5, 13), (date, 13.2, 16.2)):
        path = ET.SubElement(strip, 'path', d=pixels(label), fill='#ff0000', opacity='0')
        ET.SubElement(path, 'animate', attributeName='opacity', calcMode='discrete',
                      dur=f'{cycle}s', repeatCount='indefinite', values='0;1;0;0',
                      keyTimes=f'0;{start/cycle:.9f};{stop/cycle:.9f};1')
    return ET.tostring(root, encoding='unicode')


def light_panel(markup):
    """Use a pale housing and dark red pixels without changing the animation."""
    filters = (
        '<defs><filter id="housing" color-interpolation-filters="sRGB">'
        '<feColorMatrix values="-.32 .16 0 0 .97  -.47 .25 0 0 .98  -.48 .32 0 0 .99  0 0 0 1 0"/>'
        '</filter><filter id="pixels" color-interpolation-filters="sRGB">'
        '<feColorMatrix values="0 0 0 0 .62  0 0 0 0 .045  0 0 0 0 .08  0 0 0 1 0"/>'
        '</filter></defs>'
    )
    return (markup.replace('<image width="249"', filters + '<image filter="url(#housing)" width="249"')
            .replace('<image width="1310"', '<image filter="url(#pixels)" width="1310"')
            .replace('#ff0000', '#9e0b14'))
