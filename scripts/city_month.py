"""Monthly commit skyline. Concept inspired by https://github.com/pinkpixel-dev/skyline.

The renderer uses the profile's existing local-date histogram, never repository names.
Weekly heights and window layout follow Skyline (Apache 2.0).
"""
from calendar import monthrange
from datetime import date, timedelta
from math import log1p, floor
from random import Random

_MONTHS = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()
_DARK = '0d1117 30363d ffba18 c9d1d9 99a9bb 17212e 243548 46617f 7696b9 293b4c ffcc55 ffeb9d ffa330 ff7853'
_LIGHT = 'ffffff b7c1cc 242f3e 1f2937 475569 e9eff5 dce6ef 93abc0 496684 c4d1dc b36000 965000 d25015 c2371a'


def _colors(palette):
    return ''.join(f'.{name}{{fill:#{color}}}' for name, color in zip(
        'sky frame heading text dim far near line edge off warm gold orange peak'.split(),
        palette.split()))


def mix(a, b, c):
    # Adapted from pinkpixel-dev/skyline internal/city/city.go.
    h = 2166136261
    for v in (a, b, c):
        h = ((h ^ v) * 16777619) & 0xffffffff
        h ^= h >> 13
    return h


def render(daily, today, light=None, mobile=False):
    end = today.replace(day=monthrange(today.year, today.month)[1])
    first = date(today.year - (today.month < 12), today.month % 12 + 1, 1)
    months = []
    weeks = []
    day = first
    while day <= end:
        if day.day == 1:
            months.append([day, 0])
        if not weeks or len(weeks[-1][1]) == 7:
            weeks.append((day, []))
        count = daily.get(day, 0) if day <= today else 0
        months[-1][1] += count
        weeks[-1][1].append(count)
        day += timedelta(days=1)
    peak = max(sum(w) for _, w in weeks)
    best = max(v for _, v in months)
    width, height = (480, 512) if mobile else (1092, 380)
    inset = 16
    theme = _colors(_LIGHT if light else _DARK)
    desc = ', '.join(f'{_MONTHS[d.month-1]} {d.year} {v:,}' for d,v in months)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
           f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc" '
           'font-family="monospace" text-anchor="middle">',
           '<title id="title">Commits by Month</title>',
           f'<desc id="desc">Monthly commits in São Paulo time. Each tower covers up to seven '
           f'days. Heights use a logarithmic scale. {desc}.</desc>',
           '<style>' + theme + '.f{animation:flick 5.8s infinite steps(1)}'
           '.tw{animation:twinkle 2.6s infinite ease-in-out}'
           '@keyframes flick{0%,100%{opacity:1}62%{opacity:.25}66%{opacity:.75}71%{opacity:.4}76%{opacity:1}}'
           '@keyframes twinkle{0%,100%{opacity:.22;transform:scale(.72)}'
           '42%{opacity:1;transform:scale(1.12)}63%{opacity:.58;transform:scale(.91)}}'
           '@media(prefers-reduced-motion:reduce){.f,.tw{animation:none}}</style>']
    add = out.append

    def box(x, y, w, h, color, radius=0):
        add(f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{h}" rx="{radius}" class="{color}"/>')

    def label(x, y, s, color, size=12, bold=False):
        add(f'<text x="{x:.1f}" y="{y}" font-size="{size}" font-weight="{700 if bold else 400}" '
            f'class="{color}">{s}</text>')

    box(0, 0, width, height, 'sky')
    margin = 3 if mobile else 9
    box(margin, 13, width-2*margin, height-28, 'frame', 5)
    box(margin+1, 14, width-2*margin-2, height-30, 'sky', 4)
    box(margin+12, 0, 194, 24, 'sky')
    label(margin+109, 19, 'Commits by Month', 'heading', 17, True)
    box(width-margin-251, height-26, 239, 22, 'sky')
    label(width-margin-131, height-10, 'weekly towers · log scale', 'dim', 15)
    rng = Random(52)
    antenna = False
    for row, (lo, hi) in enumerate([(0,26),(26,53)] if mobile else [(0,53)]):
        ground = 200+234*row if mobile else 308
        step = 10 if mobile else 18
        pitch = (width-2*inset)/(hi-lo)
        for layer, span, high in [('far', 14, 42), ('near', 10, 23)]:
            for left in range(inset,width-inset,span):
                h = rng.randint(4,high)
                box(left,ground-h,min(span,width-inset-left),h,layer)
        box(inset, ground, width-2*inset, 1, 'line')
        # Stable positions keep the sky still across refreshed data.
        stars = Random(1092+row)
        points = []
        for k in range(45 if mobile else 116):
            for _ in range(20):
                sx = stars.randrange(inset+7, width-inset-7)
                sy = stars.randrange(ground-165 if mobile else 34, ground-46)
                if all((sx-u)**2+(sy-v)**2 > 15**2 for u,v in points):
                    break
            else:
                continue
            points.append((sx,sy))
            bright = k % 5 == 0
            r = stars.choice((3.3,4.2,5.2,6.3)) if bright else stars.choice((.7,1,1.2,1.5))
            duration = stars.uniform(1.7,3.1) if bright else stars.uniform(2.4,4.8)
            delay = stars.random()*duration
            color = ('#41628b' if light else '#badaff') if bright else ('#637fa0' if light else '#7799bc')
            if bright and k%4==0:
                color = '#9a6414' if light else '#ffe0a1'
            add(f'<g transform="translate({sx} {sy})" fill="{color}">')
            if bright or k%3==0:
                add(f'<g class="tw" style="animation-duration:{duration:.2f}s;animation-delay:-{delay:.2f}s">')
            else:
                add('<g opacity=".65">')
            if bright:
                add(f'<g transform="scale({r})"><circle r="1.3" opacity=".06"/>'
                    '<path d="M0 -1 Q.1 -.1 .88 0 Q.1 .1 0 1 Q-.1 .1 -.88 0 Q-.1 -.1 0 -1Z"/></g>')
            else:
                add(f'<circle r="{r}"/>')
            add('</g></g>')
        for i in range(lo,hi):
            start, week = weeks[i]
            count = sum(week)
            floors = 1 + floor(.5+13*log1p(count)/log1p(peak)) if count else 1
            x = inset+(i-lo+.5)*pitch
            roof = ground-floors*step
            if not count:
                continue
            add(f'<g><title>{start.isoformat()} · {count:,} commits</title>')
            box(x-pitch/2+1,roof,pitch-2,ground-roof,'sky')
            for side in (-1,1):
                box(x+side*(pitch/2-1.5),roof,1,ground-roof,'line')
            box(x-pitch/2+1,roof,pitch-2,2,'edge')
            if count==peak and not antenna:
                antenna=True
                box(x-.5,roof-10,1,10,'edge')
                label(x,roof-9,'+','peak',13,True)
            elif i%3:
                box(x-2,roof-4,4,4,'line')
            for level in range(floors):
                y = 15-level
                for dx in range(2):
                    v = week[(level*2+dx)%len(week)]
                    color = 'off' if not v else 'gold' if v<4 else 'warm' if v<12 else 'orange'
                    flicker = v and mix(i,y,dx)%5==0
                    delay = ((2*i+dx)*7+y*13)%70/10
                    add(f'<g class="{"f" if flicker else ""}" style="animation-delay:-{delay}s">')
                    cx = x+(dx-.5)*pitch*.42
                    cy = ground-(level+.5)*step
                    if v:
                        w, h = (3.4,4) if mobile else (4,5.5)
                        box(cx-w/2,cy-h/2,w,h,color,.65)
                    else:
                        box(cx-1,cy-1,2,2,'off',.6)
                    add('</g>')
            add('</g>')
        n = 6 if mobile else 12
        for j,(d,total) in enumerate(months[row*n:(row+1)*n]):
            center = inset+(j+.5)*(width-2*inset)/n
            label(center,ground+20,_MONTHS[d.month-1],'dim',16)
            label(center,ground+40,f'{total:,}','heading' if best and total==best else
                  ('text' if total else 'dim'),17,True)
    return ''.join(out)+'</svg>'
