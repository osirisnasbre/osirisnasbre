from html import escape
import json
from pathlib import Path
import subprocess
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
ACCOUNT = 'osirisnasbre'


def github(path):
    request = Request('https://api.github.com' + path, headers={'Accept': 'application/vnd.github+json'})
    with urlopen(request, timeout=20) as response:
        return json.load(response)


profile = github(f'/users/{ACCOUNT}')
stars = 0
for page in range(1, (profile['public_repos'] + 99) // 100 + 1):
    stars += sum(repo['stargazers_count'] for repo in github(f'/users/{ACCOUNT}/repos?per_page=100&page={page}'))

history = subprocess.check_output(
    ['git', 'log', '--no-merges', f'--author={ACCOUNT} <', '--format=format:commit', '--numstat', '--', '.',
     ':(exclude)github-stats*.svg'],
    cwd=ROOT, text=True,
)
commits = added = removed = 0
for line in history.splitlines():
    if line == 'commit':
        commits += 1
        continue
    fields = line.split('\t', 2)
    if len(fields) == 3 and fields[0].isdigit() and fields[1].isdigit():
        added += int(fields[0])
        removed += int(fields[1])

contributed = {
    event['repo']['name']
    for event in github(f'/users/{ACCOUNT}/events/public?per_page=100')
    if event['type'] in {'PushEvent', 'PullRequestEvent'}
    and not event['repo']['name'].lower().startswith(ACCOUNT + '/')
}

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
    rows = [
        dot + metric('Repos:', profile['public_repos'], 14)
        + span(' {', text) + metric('Contributed:', len(contributed), 16) + span('}', text)
        + divider + metric('Stars:', stars, 22),
        dot + metric('Commits:', commits, 33)
        + divider + metric('Followers:', profile['followers'], 22),
        dot + metric('Lines of Code on GitHub:', added - removed, 33)
        + span(' ( ', text) + span(f'{added:,}++', green) + span(', ', text)
        + span(f'{removed:,}--', red) + span(' )', text),
    ]
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="620" height="96" viewBox="0 0 620 96" '
        'font-family="monospace" font-size="16" xml:space="preserve">',
        '<title>GitHub Stats</title>',
        '<desc>Contributed counts other repositories in the latest public push and pull request events. '
        'Commits and line changes cover the profile repository.</desc>',
        f'<rect width="620" height="96" rx="8" fill="{bg}"/>',
        f'<text x="10" y="22" fill="{text}">- GitHub Stats</text>',
        f'<path d="M157 17H600" stroke="{text}" stroke-dasharray="6 1"/>',
        *(f'<text x="10" y="{y}">{row}</text>' for y, row in zip((43, 62, 81), rows)),
        '</svg>',
    ]
    (ROOT / f'github-stats-{theme}.svg').write_text('\n'.join(svg) + '\n', encoding='utf-8')
