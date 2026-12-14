"""Monthly commit skyline. Concept inspired by https://github.com/pinkpixel-dev/skyline.

The renderer uses the profile's existing local-date histogram, never repository names.
Each month starts its own seven-day bins so the labels and totals line up exactly.
"""
from calendar import monthrange
from datetime import date
from math import log1p
from random import Random

_MONTHS = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()
_DARK = '0d1117 30363d ffba18 c9d1d9 99a9bb 17212e 243548 46617f 7696b9 293b4c ffcc55 ffeb9d ffa330 ff7853'
_LIGHT = 'ffffff b7c1cc 242f3e 1f2937 475569 e9eff5 dce6ef 93abc0 496684 c4d1dc b36000 965000 d25015 c2371a'


def _colors(palette):
    return ''.join(f'.{name}{{fill:#{color}}}' for name, color in zip(
        'sky frame heading text dim far near line edge off warm gold orange peak'.split(),
        palette.split()))


def render(daily, today, light=None, mobile=False):
    """Render twelve calendar months ending with the current month to date."""
    months = []
    for offset in reversed(range(12)):
        year, m = divmod(today.year * 12 + today.month - 1 - offset, 12)
        month = m + 1
        days = [daily.get(date(year, month, d), 0)
                for d in range(1, (today.day if not offset else monthrange(year, month)[1]) + 1)]
        weeks = [days[i:i + 7] for i in range(0, len(days), 7)]
        months.append((year, _MONTHS[m], sum(days), weeks))
    peak = max(sum(week) for *_, weeks in months for week in weeks)
    best = max(m[2] for m in months)
    n, width, height, inset = (6, 320, 340, 13) if mobile else (12, 850, 240, 26)
    pitch = (width - 2 * inset) / n
    theme = _colors(_LIGHT if light else _DARK)
    if light is None:
        theme += '@media(prefers-color-scheme:light){' + _colors(_LIGHT) + '}'
    desc = ', '.join(f'{m} {y} {v:,}' for y, m, v, _ in months)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
           f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc" '
           'font-family="monospace" text-anchor="middle">',
           '<title id="title">Commits by Month</title>',
           f'<desc id="desc">Monthly commits in São Paulo time. Each tower covers up to seven '
           f'days. Heights use a logarithmic scale. {desc}.</desc>',
           '<style>' + theme + '@keyframes shimmer{0%,72%,100%{opacity:1}83%{opacity:.46}}'
           '@media(prefers-reduced-motion:no-preference){.glint{animation:shimmer 5s ease-in-out infinite}'
           '.pulse{animation:shimmer 3.8s ease-in-out -2s infinite}}</style>']
    add = out.append

    def box(x, y, w, h, color, radius=0):
        add(f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{h}" rx="{radius}" class="{color}"/>')

    def label(x, y, s, color, size=12, bold=False):
        add(f'<text x="{x:.1f}" y="{y}" font-size="{size}" font-weight="{700 if bold else 400}" '
            f'class="{color}">{s}</text>')

    box(0, 0, width, height, 'sky')
    margin = 3 if mobile else 9
    box(margin, 10, width-2*margin, height-23, 'frame', 5)
    box(margin+1, 11, width-2*margin-2, height-25, 'sky', 4)
    box(margin+10, 1, 148, 18, 'sky')
    label(margin+84, 15, 'Commits by Month', 'heading', 13, True)
    footer = 'weekly towers · log scale'
    box(width-margin-198, height-22, 188, 18, 'sky')
    label(width-margin-104, height-9, footer, 'dim', 11 if mobile else 12)
    rng = Random(52)
    antenna = False
    for row in range(12//n):
        ground = 132 + 147*row if mobile else 178
        step = 6 if mobile else 7
        sky = ground-(98 if mobile else 142)
        # Distant, unlit silhouette stays behind the data, including zero months.
        for layer, span, high in [('far', 11, 32), ('near', 8, 18)]:
            for left in range(inset, width-inset, span):
                h = rng.randint(4, high)
                box(left, ground-h, min(span, width-inset-left), h, layer)
        for _ in range(15 if mobile else 50):
            x, y = rng.randint(inset+4, width-inset-4), rng.randint(sky, ground-39)
            label(x, y, rng.choice('···+*'), rng.choice(('edge pulse','line','line glint')), 8)
        box(inset, ground, width-inset*2, 1, 'line')
        for j in range(n):
            year, name, total, weeks = months[row*n+j]
            center = inset+(j+.5)*pitch
            label(center, ground+16, name, 'dim', 12)
            label(center, ground+32, f'{total:,}', 'heading' if total == best and best else
                  ('text' if total else 'dim'), 12 if mobile else 13, True)
            if j:
                box(center-pitch/2, ground-1, 1, 5, 'edge')
            spacing = (pitch-4)/5
            for k, week in enumerate(weeks):
                count = sum(week)
                if not count:
                    continue
                floors = 2 + round((11 if mobile else 16)*log1p(count)/log1p(peak))
                x = center + (k-2)*spacing
                roof = ground-floors*step-2
                add(f'<g><title>{name} {7*k+1}–{7*k+len(week)}, {year} · {count:,} commits</title>')
                box(x-spacing/2+1, roof, spacing-2, ground-roof, 'sky')
                box(x-spacing/2+1, roof, 1, ground-roof, 'line')
                box(x+spacing/2-2, roof, 1, ground-roof, 'line')
                box(x-spacing/2+1, roof, spacing-2, 1, 'edge')
                if count == peak and not antenna:
                    antenna = True
                    box(x-.5, roof-9, 1, 9, 'edge')
                    label(x, roof-8, '+', 'peak pulse', 11, True)
                elif (j+k)%3:
                    box(x-2, roof-3, 4, 3, 'line')
                for floor in range(floors):
                    for col in range(2):
                        day = week[(floor*2 + col)%len(week)]
                        shade = 'off' if not day else ('gold' if day < 4 else 'warm' if day < 12 else 'orange')
                        if day and rng.randrange(5)==0:
                            shade += rng.choice((' pulse', ' glint'))
                        label(x+(col-.5)*(3 if mobile else 4), ground-2-floor*step,
                              '▪' if day else '·', shade, 6 if mobile else 8)
                add('</g>')
    return ''.join(out) + '</svg>'
