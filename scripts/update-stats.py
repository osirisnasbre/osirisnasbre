from base64 import b64encode
from datetime import datetime
from html import escape
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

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


viewer = graphql('{ viewer { id login followers { totalCount } } }')['viewer']
if viewer['login'] != ACCOUNT:
    raise RuntimeError('The stats credential must belong to ' + ACCOUNT)
followers = viewer['followers']['totalCount']
activity = graphql("""
query($prs:String!) {
  viewer { contributionsCollection { contributionYears } }
  search(query:$prs, type:ISSUE, first:1) { issueCount }
}
""", prs=f'is:pr is:merged author:{ACCOUNT}')
merged_prs = activity['search']['issueCount']
current_year = datetime.now(ZoneInfo("America/Sao_Paulo")).year
contributions_by_year = {}
for year in activity['viewer']['contributionsCollection']['contributionYears']:
    result = graphql("""
    query($from:DateTime!, $to:DateTime!) {
      viewer {
        contributionsCollection(from:$from, to:$to) {
          contributionCalendar { totalContributions }
        }
      }
    }
    """, **{'from': f'{year}-01-01T00:00:00Z', 'to': f'{year}-12-31T23:59:59Z'})
    contributions_by_year[year] = result['viewer']['contributionsCollection']['contributionCalendar']['totalContributions']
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
    annual = f' ({contributions_by_year.get(current_year, 0):,} in {current_year})'
    changes = f' ({added:,}+, {removed:,}-)'
    rows = [
        dot + metric('Repos:', len(owned), left_width)
        + divider + metric('Stars:', stars, right_width),
        dot + metric('Commits:', commits, left_width)
        + divider + metric('Followers:', followers, right_width),
        dot + metric('Contributions:', sum(contributions_by_year.values()), left_width - len(annual))
        + span(annual, value)
        + divider + metric('PRs merged:', merged_prs, right_width),
        dot + metric('Lines of Code on GitHub:', added - removed, line_width - len('. ') - len(changes))
        + span(' (', dim) + span(f'{added:,}+', green) + span(', ', text)
        + span(f'{removed:,}-', red) + span(')', text),
    ]
    cat_png = b64encode((ROOT / f'cat-side-{theme}.png').read_bytes()).decode('ascii')
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="620" height="497" viewBox="0 0 620 497" '
        'font-family="monospace" font-size="16" xml:space="preserve">',
        '<title>GitHub Stats</title>',
        '<desc>GitHub account statistics. '
        'Commits and line changes are from default-branch histories on accessible repositories.</desc>',
        f'<rect width="620" height="497" rx="10" fill="{bg}"/>',
        f'<image x="0" y="0" width="620" height="244" href="data:image/png;base64,{cat_png}"/>',
        *(f'<text x="268" y="{y}" font-size="8.8" fill="{value}">{escape(line)}</text>'
          for y, line in zip((78, 108, 138), ('I like computers, electronics, hardware, Linux and Minecraft.', 'Sometimes I make websites and themes for apps.', '(Future mechanical engineer.)'))),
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
        *(f'<text x="10" y="{y}">{row}</text>' for y, row in zip((43, 62, 81, 100), rows)),
        '</g>',
        '</svg>',
    ]
    (ROOT / f'profile-card-v12-{theme}.svg').write_text('\n'.join(svg) + '\n', encoding='utf-8')
