"""Lifetime contribution shares and recent public activity."""
from html import escape
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo
from recent import summary

LOCAL = ZoneInfo("America/Sao_Paulo")


def history(root, groups):
    lines = ["# Recent public activity", "",
             "Times are in São Paulo time. Public commits from the last 30 days are combined with up to 300 recent public GitHub events in that window. GitHub may delay or omit events. Automatic profile refreshes are excluded. On the overview, ~/ denotes a repository under osirisnasbre.",
             "", "| Date and time | Activity | Repository |", "| --- | --- | --- |"]
    for group in groups:
        for row in group:
            stamp, repo, kind, action, ref = row
            url = 'https://github.com/' + repo
            route = {'issue': 'issues', 'PR': 'pull', 'commit': 'commit'}.get(kind)
            text = summary([row])
            if route and ref:
                if kind == 'commit':
                    text = 'Commit ' + ref[:7]
                text = f'[{text}]({url}/{route}/{ref})'
            lines.append(f'| {stamp.astimezone(LOCAL):%Y-%m-%d %H:%M} | {text} | [{repo}]({url}) |')
    (root/'assets/activity.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')


def render(root, theme, totals, groups):
    history(root, groups)
    for width, folder in [(850,''), (390,'mobile/'), (600,'mobile/medium/')]:
        narrow = width == 390
        stacked = width != 850
        h = 512 if stacked else 268
        x, y = (width//2 if stacked else width//4), 120 if stacked else 134
        r = 60
        split = width//2
        left = 28 if stacked else split+23
        top = 239 if stacked else 11
        parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{h}" viewBox="0 0 {width} {h}" role="img">',
                 theme, '<title>Activity overview · all-time totals and recent public activity</title>',
                 '<style>.ink{color:#ffba18}.repo{fill:#79c0ff}@media(prefers-color-scheme:light){.ink{color:#9a6700}.repo{fill:#0969da}}</style>',
                 f'<rect width="{width}" height="{h}" fill="#0d1117"/>',
                 f'<rect x="9" y="11" width="{width-18}" height="{h-22}" rx="4" fill="none" stroke="#30363d"/>',
                 '<g font-family="DejaVu Sans Mono,monospace" font-size="13" fill="#c9d1d9">']
        def label(a,b,text,anchor='middle',attrs=''):
            parts.append(f'<text x="{a}" y="{b}" text-anchor="{anchor}" {attrs}>{escape(text)}</text>')
        divider = f'M28 239H{width-28}' if stacked else f'M{split} 30V238'
        parts.append(f'<path d="{divider}" stroke="#30363d"/>')
        parts.append('<path d="M21 11h150" stroke="#0d1117" stroke-width="16"/>')
        label(28,16,'activity overview','start','fill="#ffba18" font-weight="bold"')
        muted = 'fill="#a9b3be" font-size="12"'
        right = width - 28
        label(left,top+32,'Recent activity','start','font-weight="bold"')
        latest = groups[0][0][0].astimezone(LOCAL).date() if groups else None
        day = latest.strftime('%b %d') if latest else ''
        label(right,top+32,'Public' if narrow or not day else f'{day} · BRT','end',muted)
        for i, group in enumerate(groups[:7]):
            stamp, repo, kind, action, ref = group[0]
            line = top+60+i*(27 if stacked else 25)
            title = summary(group, compact=True)
            label(left,line,title,'start','font-size="12"')
            start = left + (160 if narrow else 164)
            end = right if narrow else right-58
            name = repo.replace('osirisnasbre/', '~/', 1) if repo.startswith('osirisnasbre/') else repo
            if len(name)*7.3 > end-start:
                name = repo.split('/')[-1]
            limit = int((end-start)/7.3)
            label(start,line,name if len(name)<=limit else name[:limit-1]+'…','start','class="repo" font-size="12"')
            if not narrow:
                local = stamp.astimezone(LOCAL)
                label(right,line,local.strftime('%H:%M' if local.date() == latest else '%b %d'),'end',muted)
        more = sum(map(len,groups[7:]))
        footer = f'and {more:,} more event' + ('s' if more != 1 else '') if more else ('No recent public activity' if not groups else '')
        label(left,h-24,footer,'start',muted)
        label(right,h-24,'View history →','end','class="repo" font-size="12"')
        label(28,39,'All time','start',muted)
        parts.append(f'<path d="M{x-r} {y}h{2*r}M{x} {y-r}v{2*r}" stroke="#818b98"/>')
        points = []
        for title,n,(dx,dy) in zip(('Commits','Pull requests','Issues','Code reviews'),totals,[(-1,0),(0,1),(1,0),(0,-1)]):
            f = n / max(sum(totals),1)
            points.append((x+dx*r*f,y+dy*r*f))
            a,b = x+dx*(r+43), y+dy*81
            label(a,b-2,title)
            pct = '<0.1%' if 0 < f < .001 else (f'{f:.1%}' if f else '0%')
            label(a,b+15,f'{n:,} · {pct}',attrs='class="ink" fill="currentColor" font-weight="bold"')
        coords = ' '.join(f'{a:.2f},{b:.2f}' for a,b in points)
        parts.append(f'<g class="ink" fill="currentColor"><polygon points="{coords}" stroke="currentColor" stroke-width="2" fill-opacity=".24"/>')
        for (a,b),n in zip(points,totals):
            if n:
                parts.append(f'<circle cx="{a:.2f}" cy="{b:.2f}" r="3"/>')
        parts.append('</g></g></svg>')
        svg = '\n'.join(parts)
        ET.fromstring(svg)
        (root/'assets'/folder/'overview.svg').write_text(svg+'\n')
