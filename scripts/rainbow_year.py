"""Isometric calendar inspired by yoshi389111/github-profile-3d-contrib.
Independent SVG renderer using only the profile's aggregated daily commits.
"""
import colorsys
from datetime import timedelta
from math import log1p, sqrt

_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def _color(hue, light):
    values = colorsys.hls_to_rgb(hue % 1, .47 if light else .51, .74)
    return "#" + "".join(f"{round(v * 255):02x}" for v in values)


def render(daily, today, light, mobile):
    # The last 365 dates always fit into 53 Sunday-first calendar columns.
    since = today - timedelta(days=364)
    first = since - timedelta(days=(since.weekday() + 1) % 7)
    stride = 20 / sqrt(3)
    counts = [daily.get(first + timedelta(days=i), 0)
              if since <= first + timedelta(days=i) <= today else 0
              for i in range(371)]
    scale = log1p(max(counts) or 1)
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="1240" height="'
           '906" viewBox="-8 -18 1240 906" role="img" aria-label="Daily commits over the past year">',
           '<style>@media(prefers-reduced-motion:reduce){.week,.roof,.wall{animation:none!important}}'
           '.roof{animation:rise 3s ease-out}.wall{animation:grow 3s ease-out}'
           '@keyframes rise{from{transform:translateY(var(--rise))}to{transform:translateY(0)}}'
           '@keyframes grow{from{transform:scaleY(var(--base))}to{transform:scaleY(1)}}']
    # Animate a single inherited fill per column. Shadows stay neutral.
    for w in range(53):
        keys = ''.join(f'{i*100/6:.3f}%{{fill:{_color(i/6-w/53,light)}}}' for i in range(7))
        out.append(f'@keyframes spectrum{w}{{{keys}}}')
    out.append('</style>')
    labels = []
    previous_month = None
    for w in range(53):
        stamp = first + timedelta(weeks=w, days=3)
        x0 = 140 + w * 20
        y0 = 157 + w * stride
        if previous_month != stamp.month and w < 51:
            if not mobile or len(labels) % 2 == 0:
                labels.append(f'<text x="{x0-110}" y="{y0+135:.1f}">{_MONTHS[stamp.month-1]}</text>')
            else:
                labels.append('')
            previous_month = stamp.month
        out.append(f'<g class="week" fill="{_color(-w/53,light)}" style="animation:spectrum{w} 10s linear infinite">')
        for d in range(7):
            i = w * 7 + d
            n = counts[i]
            ratio = log1p(n) / scale
            height = 3 + 133 * ratio
            # A three-unit base remains visible even when there were no commits.
            dim = (.58 if light else .69) if not n else .32 * (1 - ratio)
            tint = '#fff' if light else '#000'
            x, y = x0 - d * 20, y0 + d * stride
            if not since <= first + timedelta(days=i) <= today:
                continue
            out.append(f'<g transform="translate({x} {y:.2f})">')
            for side, slope, shade in [(0, 30, .16), (18, -30, .31)]:
                out.append(f'<g transform="translate({side} {10.392 if side else 0}) skewY({slope})">'
                           f'<g class="wall" style="--base:{3/height:.5f}">'
                           f'<rect y="{-height:.2f}" width="18" height="{height:.2f}"/>'
                           f'<rect y="{-height:.2f}" width="18" height="{height:.2f}" fill="{tint}" opacity="{dim:.2f}"/>'
                           f'<rect y="{-height:.2f}" width="18" height="{height:.2f}" fill="#000" opacity="{shade}"/>'
                           '</g></g>')
            out.append(f'<g transform="translate(0 {-height:.2f})">'
                       f'<g class="roof" style="--rise:{height-3:.2f}px">'
                       '<path d="M0 0l18-10.392L36 0 18 10.392Z"/>'
                       f'<path d="M0 0l18-10.392L36 0 18 10.392Z" fill="{tint}" opacity="{dim:.2f}"/>'
                       '</g></g></g>')
        out.append('</g>')
    ink = '#57606a' if light else '#939dab'
    out.append(f'<g fill="{ink}" font-family="monospace" font-size="{34 if mobile else 19}" text-anchor="middle">')
    out.extend(labels)
    out.append('</g></svg>')
    return ''.join(out)
