"""Share the all-time totals used by the profile card."""
from html import escape
from xml.etree import ElementTree as ET


def render(root, pages, theme, totals, authored):
    repos = {r['id']: r for r in pages("""
    query($cursor:String) {
      viewer {
        repositoriesContributedTo(first:100, after:$cursor, includeUserRepositories:true) {
          nodes { id visibility nameWithOwner }
          pageInfo { hasNextPage endCursor }
        }
      }
    }
    """, lambda data: data['viewer']['repositoriesContributedTo'])}
    public = [r for r in repos.values() if r['visibility'] == 'PUBLIC']
    public.sort(key=lambda r: (-len(authored.get(r['id'], ())), r['nameWithOwner']))
    names = [r['nameWithOwner'] for r in public[:3]]
    for width, folder in [(850,''), (390,'mobile/'), (600,'mobile/medium/')]:
        stacked = width == 390
        h = 404 if stacked else 236
        x, y = (width//2 if stacked else width//4), 118
        r = 60 if width != 600 else 46
        split = width//2
        left = 28 if stacked else split+23
        top = 223 if stacked else 11
        parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{h}" viewBox="0 0 {width} {h}" role="img">',
                 theme, '<title>Activity overview · all time</title>',
                 '<style>.ink{color:#ffba18}.repo{fill:#79c0ff}@media(prefers-color-scheme:light){.ink{color:#9a6700}.repo{fill:#0969da}}</style>',
                 f'<rect width="{width}" height="{h}" fill="#0d1117"/>',
                 f'<rect x="9" y="11" width="{width-18}" height="{h-22}" rx="4" fill="none" stroke="#30363d"/>',
                 '<g font-family="DejaVu Sans Mono,monospace" font-size="13" fill="#c9d1d9">']
        def label(a,b,text,anchor='middle',attrs=''):
            parts.append(f'<text x="{a}" y="{b}" text-anchor="{anchor}" {attrs}>{escape(text)}</text>')
        divider = 'M28 223H362' if stacked else f'M{split} 30V206'
        parts.append(f'<path d="{divider}" stroke="#30363d"/>')
        if not stacked:
            parts.append(f'<path d="M{left-7} 11h150" stroke="#0d1117" stroke-width="16"/>')
        label(left,top+5,'activity overview','start','fill="#ffba18" font-weight="bold"')
        label(left,top+36,'All time','start','fill="#a9b3be"')
        label(left,top+63,'Contributed to','start','font-weight="bold"')
        for i,name in enumerate(names):
            limit = (width-left-24)//8
            label(left,top+87+i*21,name if len(name)<=limit else name[:limit-1]+'…','start','class="repo"')
        other = len(repos)-len(names)
        if other or not names:
            suffix = 'other ' if names else ''
            label(left,top+87+len(names)*21, ('and ' if names else '')+str(other)+' '+suffix+('repository' if other==1 else 'repositories'),'start','fill="#a9b3be"')
        parts.append(f'<path d="M{x-r} {y}h{2*r}M{x} {y-r}v{2*r}" stroke="#818b98"/>')
        points = []
        for title,n,(dx,dy) in zip(('Commits','Pull requests','Issues','Code reviews'),totals,[(-1,0),(0,1),(1,0),(0,-1)]):
            f = n / max(sum(totals),1)
            points.append((x+dx*r*f,y+dy*r*f))
            a,b = x+dx*(r+43), y+dy*81
            label(a,b-2,title)
            label(a,b+15,'<1%' if 0<f<.01 else f'{f:.0%}',attrs='class="ink" fill="currentColor" font-weight="bold"')
        coords = ' '.join(f'{a:.2f},{b:.2f}' for a,b in points)
        parts.append(f'<g class="ink" fill="currentColor"><polygon points="{coords}" stroke="currentColor" stroke-width="2" fill-opacity=".24"/>')
        for (a,b),n in zip(points,totals):
            if n:
                parts.append(f'<circle cx="{a:.2f}" cy="{b:.2f}" r="3"/>')
        parts.append('</g></g></svg>')
        svg = '\n'.join(parts)
        ET.fromstring(svg)
        (root/'assets'/folder/'overview.svg').write_text(svg+'\n')
