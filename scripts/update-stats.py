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

rows = [
    ('Public repos', f"{profile['public_repos']:,}", 'Stars', f'{stars:,}'),
    ('Profile commits', f'{commits:,}', 'Followers', f"{profile['followers']:,}"),
    ('Profile lines', f'{added - removed:,}', 'Changes', f'+{added:,} / −{removed:,}'),
]
for theme, bg, text, label, value, dim in [
    ('dark', '#161b22', '#c9d1d9', '#ffa657', '#a5d6ff', '#616e7f'),
    ('light', '#f6f8fa', '#24292f', '#953800', '#0a3069', '#57606a'),
]:
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="850" height="150" viewBox="0 0 850 150" font-family="monospace" font-size="17">',
        f'<rect width="850" height="150" rx="14" fill="{bg}"/>',
        f'<text x="22" y="32" fill="{text}">- GitHub Stats</text>',
        f'<path d="M171 26H825" stroke="{dim}"/>',
    ]
    for y, (left, left_value, right, right_value) in zip((64, 94, 124), rows):
        out.append(
            f'<text x="22" y="{y}" fill="{dim}">.</text>'
            f'<text x="39" y="{y}" fill="{label}">{escape(left)}:</text>'
            f'<text x="388" y="{y}" fill="{value}" text-anchor="end">{escape(left_value)}</text>'
            f'<text x="423" y="{y}" fill="{dim}">|</text>'
            f'<text x="450" y="{y}" fill="{label}">{escape(right)}:</text>'
            f'<text x="825" y="{y}" fill="{value}" text-anchor="end">{escape(right_value)}</text>'
        )
    (ROOT / f'github-stats-{theme}.svg').write_text('\n'.join(out + ['</svg>', '']), encoding='utf-8')
