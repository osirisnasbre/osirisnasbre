from base64 import b64encode
from collections import Counter
from html import escape
import json
from math import cos, sin, tau
import os
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
ACCOUNT = 'osirisnasbre'


def graphql(query, **variables):
    request = Request(
        'https://api.github.com/graphql',
        data=json.dumps({'query': query, 'variables': variables}).encode(),
        headers={
            'Authorization': 'Bearer ' + os.environ['GH_TOKEN'],
            'Content-Type': 'application/json',
        },
    )
    with urlopen(request, timeout=45) as response:
        payload = json.load(response)
    if payload.get('errors'):
        raise RuntimeError('GitHub GraphQL failed: ' + payload['errors'][0]['message'])
    return payload['data']


def pages(query, select, **variables):
    cursor = None
    while True:
        connection = select(graphql(query, cursor=cursor, **variables))
        yield from connection['nodes']
        info = connection['pageInfo']
        if not info['hasNextPage']:
            return
        cursor = info['endCursor']


def language_chart(repositories):
    counts = Counter()
    for repo in repositories:
        request = Request(
            'https://api.github.com/repos/' + repo['nameWithOwner'] + '/languages',
            headers={
                'Authorization': 'Bearer ' + os.environ['GH_TOKEN'],
                'User-Agent': ACCOUNT + '-profile-stats',
            },
        )
        with urlopen(request, timeout=45) as response:
            counts.update(json.load(response))

    total = sum(counts.values())
    rows = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:5]
    other = total - sum(size for _, size in rows)
    if other:
        rows.append(('Other', other))
    colors = ['#b580ff', '#ff7847', '#ffe744', '#38b6ff', '#ff58ad']

    middles = []
    offset = 0
    for _, size in rows:
        middles.append((offset + size / 2) / total)
        offset += size
    cuts = sorted({0, .5, *(middle % .5 for middle in middles)})
    rotations = [
        (right - left, (left + right) / 2)
        for left, right in zip(cuts, cuts[1:])
        if abs(2 * sum((middle - (left + right) / 2) % 1 < .5 for middle in middles) - len(rows)) <= 1
    ]
    rotation = max(rotations, default=(0, 0))[1]

    def point(turn, radius=91):
        angle = (turn - rotation - .25) * tau
        return 300 + radius * cos(angle), 150 + radius * sin(angle)

    def coordinates(point):
        return f'{point[0]:.5f} {point[1]:.5f}'

    description = ', '.join(f'{name} {size / total:.2%}' for name, size in rows)
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 300" width="600" height="300" role="img" aria-labelledby="title description">',
        '<title id="title">Most used languages</title>',
        f'<desc id="description">Share of detected bytes across {len(repositories)} repositories. {escape(description or "No detected languages")}.</desc>',
        """<style>
          .surface { fill: #151b23; }
          .border { fill: none; stroke: #303844; }
          .primary { fill: #edf2f7; }
          .guide-outline { stroke: none; }
          .arrow { fill: #fff; }
          .secondary { fill: #a8b4c4; }
          @media (prefers-color-scheme: light) {
            .surface { fill: #f6f8fa; }
            .border { stroke: #d0d7de; }
            .primary { fill: #1f2328; }
            .guide-outline, .arrow { stroke: #59636e; }
            .secondary { fill: #59636e; }
          }
        </style>""",
        '<rect class="surface" x="0.5" y="0.5" width="599" height="299" rx="15"/>',
        '<rect class="border" x="0.5" y="0.5" width="599" height="299" rx="15"/>',
        '<g font-family="system-ui, Segoe UI, sans-serif">',
    ]
    if not rows:
        svg.append('<text class="primary" x="300" y="150" text-anchor="middle">No detected languages</text>')

    offset = 0
    labels = {-1: [], 1: []}
    for index, (name, size) in enumerate(rows):
        color = '#26efae' if name == 'Other' else colors[index]
        start = offset / total
        offset += size
        end = offset / total
        if size == total:
            svg.append(f'<circle cx="300" cy="150" r="91" fill="{color}"/>')
            middle = .25
        else:
            large = int(size * 2 > total)
            svg.append(f'<path d="M 300 150 L {coordinates(point(start))} A 91 91 0 {large} 1 {coordinates(point(end))} Z" fill="{color}"/>')
            middle = (start + end) / 2
        edge = point(middle)
        elbow = point(middle, 101)
        side = 1 if (middle - rotation) % 1 < .5 else -1
        labels[side].append((edge, elbow, name, size))

    if rows:
        svg.extend([
            '<circle class="surface" cx="300" cy="150" r="60"/>',
            '<text class="primary" x="300" y="151" text-anchor="middle" font-size="29" font-weight="650">Top 5</text>',
            '<text class="secondary" x="300" y="172" text-anchor="middle" font-size="13">Languages</text>',
        ])
    for side, entries in labels.items():
        entries.sort(key=lambda entry: entry[1][1])
        anchor = 'start' if side == 1 else 'end'
        for index, (edge, elbow, name, size) in enumerate(entries):
            y = 150 + (index - (len(entries) - 1) / 2) * 70
            end_x = 300 + side * 129
            text_x = end_x + side * 9
            bend_x = end_x - side * 14
            guide = (
                f'M {coordinates(edge)} Q {coordinates(elbow)} {bend_x - side * 12} {(elbow[1] + y) / 2:.2f} '
                f'Q {bend_x} {y:.2f} {end_x} {y:.2f}'
            )
            svg.extend([
                f'<path class="guide-outline" d="{guide}" fill="none" stroke-width="3"/>',
                f'<path d="{guide}" fill="none" stroke="#fff" stroke-width="1.5"/>',
                f'<path class="arrow" d="M {end_x} {y:.2f} l {-6 * side} -3.5 v 7 Z" stroke-width="0.8"/>',
                f'<text class="primary" x="{text_x}" y="{y - 3:.2f}" text-anchor="{anchor}" font-size="19" font-weight="600">{escape(name)}</text>',
                f'<text class="secondary" x="{text_x}" y="{y + 14:.2f}" text-anchor="{anchor}" font-family="ui-monospace, monospace" font-size="17">{size / total:.2%}</text>',
            ])
    return '\n'.join(svg + ['</g>', '</svg>']) + '\n'


viewer = graphql("""
{
  viewer {
    id
    login
    followers { totalCount }
    repositoriesContributedTo(first:1, includeUserRepositories:true) { totalCount }
  }
}
""")['viewer']
if viewer['login'] != ACCOUNT:
    raise RuntimeError('The stats credential must belong to ' + ACCOUNT)
followers = viewer['followers']['totalCount']
repositories = list(pages("""
query($cursor:String) {
  viewer {
    repositories(first:100, after:$cursor, affiliations:[OWNER,COLLABORATOR,ORGANIZATION_MEMBER]) {
      nodes { id nameWithOwner stargazerCount owner { login } defaultBranchRef { target { oid } } }
      pageInfo { hasNextPage endCursor }
    }
  }
}
""", lambda data: data['viewer']['repositories']))
owned = [repo for repo in repositories if repo['owner']['login'] == ACCOUNT]
contributed = viewer['repositoriesContributedTo']['totalCount'] - len(owned)
stars = sum(repo['stargazerCount'] for repo in owned)
commits = added = removed = 0
seen = set()
for repo in repositories:
    branch = repo['defaultBranchRef']
    if branch is None:
        continue
    for commit in pages("""
    query($repo:ID!, $tip:GitObjectID!, $author:ID!, $cursor:String) {
      node(id:$repo) {
        ... on Repository {
          object(oid:$tip) {
            ... on Commit {
              history(first:100, after:$cursor, author:{id:$author}) {
                nodes { oid additions deletions messageHeadline }
                pageInfo { hasNextPage endCursor }
              }
            }
          }
        }
      }
    }
    """, lambda data: data['node']['object']['history'],
        repo=repo['id'], tip=branch['target']['oid'], author=viewer['id']):
        if commit['oid'] in seen or commit['messageHeadline'] == 'Refresh GitHub profile stats':
            continue
        seen.add(commit['oid'])
        commits += 1
        added += commit['additions']
        removed += commit['deletions']

chart = language_chart(owned)

contacts = [
    ('Reddit', '@osirisnasbre'),
    ('Instagram', '@osirisnasbre'),
    ('X', '@osirisnasbre'),
    ('LinkedIn', '@osirisnasbre'),
    ('Discord', '@osirisnasbre'),
]
for theme, bg, text, label, value, dim, green, red in [
    ('dark', '#161b22', '#c9d1d9', '#ffa657', '#a5d6ff', '#616e7f', '#3fb950', '#f85149'),
    ('light', '#f6f8fa', '#24292f', '#953800', '#0a3069', '#57606a', '#1a7f37', '#cf222e'),
]:
    def span(content, color):
        return f'<tspan fill="{color}">{escape(str(content))}</tspan>'

    def metric(name, number, width):
        number = f'{number:,}'
        leader = ' ' + '.' * max(0, width - len(name) - len(number) - 2) + ' '
        return span(name, label) + span(leader, dim) + span(number, value)

    dot = span('. ', dim)
    divider = span(' | ', text)
    line_width = 75
    left_width = 33
    right_width = line_width - len('.  | ') - left_width
    changes = f' ({added:,}+, {removed:,}-)'
    repo_metric = metric('Repos:', len(owned), left_width)
    if contributed > 0:
        contributed_suffix = f' {{contributed: {contributed:,}}}'
        repo_metric = (
            metric('Repos:', len(owned), left_width - len(contributed_suffix))
            + span(' {', dim) + span('contributed:', label)
            + span(f' {contributed:,}', value) + span('}', dim)
        )
    rows = [
        dot + repo_metric
        + divider + metric('Stars:', stars, right_width),
        dot + metric('Commits:', commits, left_width)
        + divider + metric('Followers:', followers, right_width),
        dot + metric('Lines of Code on GitHub:', added - removed, line_width - len('. ') - len(changes))
        + span(' (', dim) + span(f'{added:,}+', green) + span(', ', text)
        + span(f'{removed:,}-', red) + span(')', dim),
    ]
    cat_png = b64encode((ROOT / f'cat-side-{theme}.png').read_bytes()).decode('ascii')
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="620" height="478" viewBox="0 0 620 478" '
        'font-family="monospace" font-size="16" xml:space="preserve">',
        '<title>GitHub Stats</title>',
        '<desc>GitHub account statistics. '
        'Commits and line changes are from default-branch histories on accessible repositories.</desc>',
        f'<rect width="620" height="478" rx="10" fill="{bg}"/>',
        f'<image x="0" y="0" width="620" height="244" href="data:image/png;base64,{cat_png}"/>',
        *(f'<text x="268" y="{y}" font-size="8.8" fill="{value}">{escape(line)}</text>'
          for y, line in zip((72, 85, 108, 138), ('I like Linux, iOS jailbreaking, Minecraft servers,', 'and electromechanics.', 'Sometimes I make websites and themes for apps.', '(Future mechanical engineer.)'))),
        '<g transform="translate(0 232)" font-size="13">',
        f'<text x="10" y="22" fill="{text}">- Contact</text>',
        f'<path d="M91 17H600" stroke="{text}" stroke-dasharray="6 1"/>',
        *(f'<text x="10" y="{43 + index * 19}">{dot}'
          f'{span(name + ":", label)}'
          f'{span(" " + "." * (line_width - 5 - len(name) - len(handle)) + " ", dim)}'
          f'{span(handle, value)}</text>'
          for index, (name, handle) in enumerate(contacts)),
        '</g>',
        '<g transform="translate(0 374)" font-size="13">',
        f'<text x="10" y="22" fill="{text}">- GitHub Stats</text>',
        f'<path d="M129 17H600" stroke="{text}" stroke-dasharray="6 1"/>',
        *(f'<text x="10" y="{y}">{row}</text>' for y, row in zip((43, 62, 81), rows)),
        '</g>',
        '</svg>',
    ]
    (ROOT / f'profile-card-v12-{theme}.svg').write_text('\n'.join(svg) + '\n', encoding='utf-8')

(ROOT / 'assets/top-languages.svg').write_text(chart, encoding='utf-8')
