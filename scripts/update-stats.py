from base64 import b64encode
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, InvalidOperation
from datetime import datetime, timedelta, timezone
from html import escape
import json
import os
import sys
from pathlib import Path
from time import sleep
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

import overview
import recent
from led import render as render_led

ROOT = Path(__file__).resolve().parents[1]
ACCOUNT = 'osirisnasbre'


def graphql(query, *, allow_missing=False, **variables):
    request = Request(
        'https://api.github.com/graphql',
        data=json.dumps({'query': query, 'variables': variables}).encode(),
        headers={
            'Authorization': 'Bearer ' + os.environ['GH_TOKEN'],
            'Content-Type': 'application/json',
        },
    )
    for attempt in range(3):
        try:
            with urlopen(request, timeout=45) as response:
                payload = json.load(response)
            break
        except HTTPError as error:
            if error.code not in (500, 502, 503, 504) or attempt == 2:
                raise
            sleep(2 ** attempt)
    if payload.get('errors') and not (allow_missing and payload.get('data') and
            all(e.get('type') == 'NOT_FOUND' for e in payload['errors'])):
        raise RuntimeError('GitHub GraphQL failed: ' + payload['errors'][0]['message'])
    return payload['data']


def pages(query, select, *, initial=None, **variables):
    connection = initial if initial is not None else select(graphql(query, cursor=None, **variables))
    while True:
        yield from connection['nodes']
        info = connection['pageInfo']
        if not info['hasNextPage']:
            return
        connection = select(graphql(query, cursor=info['endCursor'], **variables))


def histories(batch):
    """Batch independent histories, keeping a separate cursor for each tip."""
    rows = [[] for _ in batch]
    cursors = dict.fromkeys(range(len(batch)))
    while cursors:
        fields = []
        for i, cursor in cursors.items():
            repo, tip = batch[i]
            fields.append(
                f"r{i}:node(id:{json.dumps(repo['id'])})"
                "{ ... on Repository { object(oid:" + json.dumps(tip) + ") { ... on Commit {"
                " history(first:100, author:{id:$author}, after:" + json.dumps(cursor) + """) {
                    nodes { oid additions deletions messageHeadline authoredDate author { user { id } } }
                    pageInfo { hasNextPage endCursor }
                  }
                } } } }""")
        data = graphql('query($author:ID!) {' + ' '.join(fields) + '}', author=viewer['id'])
        pending = {}
        for i in cursors:
            page = data[f'r{i}']['object']['history']
            rows[i].extend(page['nodes'])
            if page['pageInfo']['hasNextPage']:
                pending[i] = page['pageInfo']['endCursor']
        cursors = pending
    return [(repo, rows[i]) for i, (repo, _) in enumerate(batch)]


def read_profile_views():
    # Odo increments the README image request. Stats only reads the counter.
    url = f'https://odo.umt0x.workers.dev/@{ACCOUNT}?theme=flat&render=true&animation=none'
    try:
        request = Request(url, headers={'User-Agent': 'GitHubProfileStats/1.0'})
        with urlopen(request, timeout=10) as response:
            badge = ElementTree.fromstring(response.read(64 * 1024))
        label = badge.findtext('.//{http://www.w3.org/2000/svg}text', '').strip()
        if label.isdecimal():
            return int(label)
        # Preserve Odo's abbreviation once the flat badge rounds the count.
        if label[-1:] in ('K', 'M', 'B') and Decimal(label[:-1]).is_finite():
            return label
        raise ValueError(f'unexpected view count: {label!r}')
    except (OSError, ElementTree.ParseError, InvalidOperation, ValueError) as error:
        print(f'Could not read Odo counter: {error}', file=sys.stderr)
        return None


profile_views = read_profile_views()
viewer = graphql("""
{
  viewer {
    id
    login
    followers { totalCount }
    contributionsCollection { contributionYears }
    repositoriesContributedTo(first:1, includeUserRepositories:false) { totalCount }
  }
}
""")['viewer']
if viewer['login'] != ACCOUNT:
    raise RuntimeError('The stats credential must belong to ' + ACCOUNT)
followers = viewer['followers']['totalCount']
now_utc = datetime.now(timezone.utc)
review_years = viewer['contributionsCollection']['contributionYears']
code_reviews = 0
for year in review_years:
    start = datetime(year, 1, 1, tzinfo=timezone.utc)
    end = min(now_utc, start.replace(year=year + 1) - timedelta(seconds=1))
    result = graphql("""
    query($start:DateTime!, $end:DateTime!) {
      viewer {
        contributionsCollection(from:$start, to:$end) {
          totalPullRequestReviewContributions
        }
      }
    }
    """, start=start.isoformat(), end=end.isoformat())
    code_reviews += result['viewer']['contributionsCollection']['totalPullRequestReviewContributions']
activity = graphql("""
query($prs:String!, $merged:String!, $issues:String!) {
  authoredPRs: search(query:$prs, type:ISSUE, first:1) { issueCount }
  mergedPRs: search(query:$merged, type:ISSUE, first:1) { issueCount }
  authoredIssues: search(query:$issues, type:ISSUE, first:1) { issueCount }
}
""", prs=f'is:pr author:{ACCOUNT}', merged=f'is:pr is:merged author:{ACCOUNT}',
     issues=f'is:issue author:{ACCOUNT}')
total_prs = activity['authoredPRs']['issueCount']
merged_prs = activity['mergedPRs']['issueCount']
issues = activity['authoredIssues']['issueCount']
repositories = list(pages("""
query($cursor:String) {
  viewer {
    repositories(first:100, after:$cursor, affiliations:[OWNER,COLLABORATOR,ORGANIZATION_MEMBER]) {
      nodes { id nameWithOwner isFork visibility stargazerCount owner { login }
              languages(first:100) { nodes { name color } }
              refs(refPrefix:"refs/heads/", first:100) {
                nodes { target { oid } }
                pageInfo { hasNextPage endCursor }
              } }
      pageInfo { hasNextPage endCursor }
    }
  }
}
""", lambda data: data['viewer']['repositories']))
owned = [repo for repo in repositories if repo['owner']['login'] == ACCOUNT]
contributed = viewer['repositoriesContributedTo']['totalCount']
stars = sum(repo['stargazerCount'] for repo in owned)
commits = external_commits = added = removed = 0
seen = set()
primary_authored = {}
public_commits = []
daily_commits = Counter()
commit_hours = [0] * 24
commit_weekdays = [0] * 7
timezone = ZoneInfo('America/Sao_Paulo')
branch_tips = set()
external = {repo['id']: repo for repo in repositories if repo['owner']['login'] != ACCOUNT}
for repo in pages("""
query($cursor:String) {
  viewer {
    repositoriesContributedTo(first:100, after:$cursor, includeUserRepositories:false, contributionTypes:[COMMIT]) {
      nodes { id nameWithOwner visibility
              refs(refPrefix:"refs/heads/", first:100) {
                nodes { target { oid } }
                pageInfo { hasNextPage endCursor }
              } }
      pageInfo { hasNextPage endCursor }
    }
  }
}
""", lambda data: data['viewer']['repositoriesContributedTo']):
    external[repo['id']] = repo

# Process owned repositories first so shared history counts only once.
trend = []
tips = []
for repo in [*owned, *external.values()]:
    branches = pages("""
    query($repo:ID!, $cursor:String) {
      node(id:$repo) {
        ... on Repository {
          refs(refPrefix:"refs/heads/", first:100, after:$cursor) {
            nodes { target { oid } }
            pageInfo { hasNextPage endCursor }
          }
        }
      }
    }
    """, lambda data: data['node']['refs'], repo=repo['id'], initial=repo['refs'])
    for branch in branches:
        tip = branch['target']['oid']
        if tip in branch_tips:
            continue
        branch_tips.add(tip)
        tips.append((repo, tip))

# Bound request size and concurrency. map returns batches in input order so
# deduplication and attribution always favor the first repository above.
batches = (tips[i:i + 8] for i in range(0, len(tips), 8))
with ThreadPoolExecutor(max_workers=3) as pool:
    ordered = pool.map(histories, batches)
    for repo, history in (row for batch in ordered for row in batch):
        for commit in history:
            if commit['oid'] in seen:
                continue
            if (repo['nameWithOwner'] == f'{ACCOUNT}/{ACCOUNT}'
                    and commit['messageHeadline'] == 'Refresh GitHub profile stats'):
                continue
            if ((commit.get('author') or {}).get('user') or {}).get('id') == viewer['id']:
                primary_authored.setdefault(repo['id'], set()).add(commit['oid'])
            seen.add(commit['oid'])
            authored_at = datetime.fromisoformat(commit['authoredDate']).astimezone(timezone)
            if repo["visibility"] == "PUBLIC" and authored_at >= now_utc - timedelta(days=30):
                public_commits.append((authored_at, repo["nameWithOwner"], commit["oid"]))
            daily_commits[authored_at.date()] += 1
            commit_hours[authored_at.hour] += 1
            commit_weekdays[authored_at.weekday()] += 1
            if repo['id'] in external:
                external_commits += 1
            else:
                commits += 1
            added += commit['additions']
            removed += commit['deletions']
            trend.append((repo["nameWithOwner"], authored_at, commit["additions"], commit["deletions"]))

contacts = [
    ('Reddit', '@osirisnasbre'),
    ('Instagram', '@osirisnasbre'),
    ('X', '@osirisnasbre'),
    ('LinkedIn', '@osirisnasbre'),
    ('Discord', '@osirisnasbre'),
]
marquee = render_led((ROOT / "assets/profile-automation-led.svg").read_text(encoding="utf-8").strip(), datetime.now(timezone))
for theme, bg, text, label, value, dim, green, red in [
    ('dark', '#161b22', '#c9d1d9', '#ffa657', '#a5d6ff', '#616e7f', '#3fb950', '#f85149'),
    ('light', '#f6f8fa', '#24292f', '#953800', '#0a3069', '#57606a', '#1a7f37', '#cf222e'),
]:
    def span(content, color):
        return f'<tspan fill="{color}">{escape(str(content))}</tspan>'

    def metric(name, number, width):
        number = f'{number:,}' if isinstance(number, int) else number or 'N/A'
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
    merged_suffix = f' ({merged_prs:,} merged)'
    external_suffix = f' ({external_commits:,} contributed)' if external_commits else ''
    rows = [
        dot + repo_metric
        + divider + metric('Commits:', commits, right_width - len(external_suffix))
        + span(external_suffix, dim),
        dot + metric('Stars:', stars, left_width)
        + divider + metric('PRs:', total_prs, right_width - len(merged_suffix))
        + span(merged_suffix, dim),
        dot + metric('Followers:', followers, left_width)
        + divider + metric('Issues:', issues, right_width),
        dot + metric('Profile Views:', profile_views, left_width)
        + divider + metric('Code Reviews:', code_reviews, right_width),
        dot + metric('Lines of Code on GitHub:', added - removed, line_width - len('. ') - len(changes))
        + span(' (', dim) + span(f'{added:,}+', green) + span(', ', text)
        + span(f'{removed:,}-', red) + span(')', dim),
    ]
    cat_png = b64encode((ROOT / f'cat-side-{theme}.png').read_bytes()).decode('ascii')
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="620" height="570" viewBox="0 0 620 570" '
        'font-family="monospace" font-size="16" xml:space="preserve">',
        '<title>GitHub Stats</title>',
        '<desc>GitHub account statistics. '
        'Unique authored commits and lines added minus lines removed across all accessible branches, excluding automatic profile updates.</desc>',
        f'<rect width="620" height="570" rx="10" fill="{bg}"/>',
        f'<image x="0" y="0" width="620" height="298" href="data:image/png;base64,{cat_png}"/>',
        '<g font-size="13">',
        f'<text x="10" y="46" fill="{text}">- osiris@nasbre</text>',
        f'<path d="M135 41H302" stroke="{text}" stroke-dasharray="6 1"/>',
        *(f'<text x="{10 if first else 24}" y="{y}" font-size="12">'
          f'{dot if first else ""}<tspan fill="{value}"{fit}>{escape(line)}</tspan></text>'
          for y, first, line, fit in (
              (68, True, 'I tinker with a bit of everything', ''),
              (85, False, 'just to see how it works.', ''),
              (108, True, "I'm into Linux, iOS jailbreaking,", ''),
              (125, False, 'automation, and electromechanics.', ''),
              (148, True, 'I build websites and app themes,', ''),
              (165, False, 'plus Minecraft servers, skins,', ''),
              (182, False, 'mods, and textures.', ''),
              (205, True, 'Future mechanical engineer.', ''),
          )),
        '</g>',
        marquee,
        '<g transform="translate(0 286)" font-size="13">',
        f'<text x="10" y="22" fill="{text}">- Contact</text>',
        f'<path d="M91 17H600" stroke="{text}" stroke-dasharray="6 1"/>',
        *(f'<text x="10" y="{43 + index * 19}">{dot}'
          f'{span(name + ":", label)}'
          f'{span(" " + "." * (line_width - 5 - len(name) - len(handle)) + " ", dim)}'
          f'{span(handle, value)}</text>'
          for index, (name, handle) in enumerate(contacts)),
        '</g>',
        '<g transform="translate(0 428)" font-size="13">',
        f'<text x="10" y="22" fill="{text}">- GitHub Stats</text>',
        f'<path d="M129 17H600" stroke="{text}" stroke-dasharray="6 1"/>',
        *(f'<text x="10" y="{y}">{row}</text>' for y, row in zip((43, 62, 81, 100, 119), rows)),
        '</g>',
        '</svg>',
    ]
    (ROOT / f'profile-card-v19-{theme}.svg').write_text('\n'.join(svg) + '\n', encoding='utf-8')


def streaks(days, today):
    runs = []
    for day in sorted(day for day in days if day <= today):
        if runs and day - runs[-1][-1] == timedelta(days=1):
            runs[-1].append(day)
        else:
            runs.append([day])
    longest = max(runs, key=len, default=[])
    current = runs[-1] if runs and (today - runs[-1][-1]).days <= 1 else []
    return current, longest, len(runs)


def period(run):
    if not run:
        return 'No streak'
    return f'{run[0]:%b %d} – {run[-1]:%b %d, %Y}'


today = datetime.now(timezone).date()
active_days = [day for day in daily_commits if day <= today]
current, longest, run_count = streaks(active_days, today)
total_commits = sum(daily_commits[day] for day in active_days)
average_streak = len(active_days) / run_count if run_count else 0
commits_per_day = total_commits / len(active_days) if active_days else 0
busiest_day = max(active_days, key=lambda day: (daily_commits[day], day), default=None)
busiest_count = daily_commits[busiest_day]
busiest_date = f'{busiest_day:%b %d, %Y}' if busiest_day else 'No commits yet'
LIGHT_THEME = '''<style>
  @media (prefers-color-scheme: light) {
    [fill="#0d1117"] { fill: #ffffff }
    [stroke="#0d1117"] { stroke: #ffffff }
    [stroke="#30363d"] { stroke: #b7c1cc }
    [fill="#30363d"], [fill="#262e39"] { fill: #d0d7de }
    [fill="#c9d1d9"] { fill: #1f2328 }
    [fill="#8b949e"], [fill="#a9b3be"] { fill: #475569 }
    [fill="#818b98"] { fill: #59636e }
    text[fill="#ffba18"] { fill: #242f3e }
    rect[fill="#ffba18"]:not([class^="language-"]) { fill: #ffc400; stroke: #bb8900; stroke-width: .6 }
    [fill="#ef5350"] { fill: #cf222e }
  }
</style>'''


metrics = [
    ('Current Streak', str(len(current)), period(current)),
    ('Longest Streak', str(len(longest)), period(longest)),
    ('Average Streak', f'{average_streak:.1f} days', f'{run_count:,} streaks'),
    ('Most Active Day', f'{busiest_count:,} commits', busiest_date),
    ('Active Days', f'{len(active_days):,}', 'All time'),
    ('Commits per Active Day', f'{commits_per_day:,.1f}', f'{total_commits:,} commits'),
]
cells = []
for i, (label, value, detail) in enumerate(metrics):
    x, y = 149 + 276 * (i % 3), 38 + 86 * (i // 3)
    cells.append(
        f'<text x="{x}" y="{y}" fill="#c9d1d9">{label}</text>'
        f'<text x="{x}" y="{y+28}" fill="#ffba18" font-size="21" font-weight="700">{value}</text>'
        f'<text x="{x}" y="{y+48}" fill="#8b949e" font-size="12">{detail}</text>'
    )

streak_svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="850" height="206" viewBox="0 0 850 206" role="img" aria-labelledby="title">
  {LIGHT_THEME}
  <title id="title">GitHub commit streaks and active days</title>
  <rect width="850" height="206" fill="#0d1117"/>
  <rect x="9.5" y="10.5" width="831" height="181" rx="4" fill="none" stroke="#30363d"/>
  <path d="M21 10.5H90" stroke="#0d1117" stroke-width="15"/>
  <path d="M287 27V176 M563 27V176 M27 101H823" stroke="#30363d"/>
  <g font-family="monospace" font-size="13">
    <text x="29" y="15" fill="#ffba18" font-weight="700">streak</text>
    <g text-anchor="middle">{''.join(cells)}</g>
  </g>
</svg>
"""
(ROOT / 'assets/profile-streak-grid.svg').write_text(streak_svg, encoding='utf-8')


def render_commit_bars(counts, days=None):
    weekly = days is not None
    width, gap = (38, 110) if weekly else (23, 31)
    title = 'Commits by weekday' if weekly else 'Commits by hour'
    axis = 'weekday from Monday to Sunday' if weekly else 'hour from 00 to 23'

    baseline = 119 if weekly else 99
    canvas = 184 if weekly else 146
    total = sum(counts)
    maximum = max(counts)
    peak = f'peak {counts.index(maximum):02}:00' if maximum else 'no commits'
    if weekly and maximum:
        peak = 'peak ' + days[counts.index(maximum)]
    bars = []
    for index, count in enumerate(counts):
        x = (76 if weekly else 57) + index * gap
        label = days[index] if weekly else f'{index:02}'
        detail = label if weekly else label + ':00'
        share = f'{100 * count / total:.2f}%' if total else '0.00%'
        percent = f' · {share}' if weekly else ''
        height = 82 * count / maximum if count else 2
        top = baseline - height
        color = '#ffba18' if count else '#30363d'
        opacity = .72 + .28 * count / maximum if count else 1
        unit = "commit" if count == 1 else "commits"
        bars.append(
            f'<rect x="{x}" y="{top:.2f}" width="{width}" height="{height:.2f}" '
            f'fill="{color}" opacity="{opacity:.3f}"><title>{detail} · {count} {unit}{percent}</title></rect>'
        )
        for y in range(baseline - 80, baseline, 16):
            if top < y:
                bars.append(f'<path d="M{x} {y}h{width}" stroke="#0d1117" stroke-opacity=".19"/>')
        if weekly or index % 3 == 0:
            bars.append(
                f'<text x="{x + width/2}" y="{baseline+17}" text-anchor="middle" font-size="{13 if weekly else 11}">{label}</text>'
            )
        if weekly:
            center = x + width / 2
            bars.append(
                f'<text x="{center}" y="{top-7:.2f}" text-anchor="middle" fill="#c9d1d9" font-weight="700">{count:,}</text>'
                f'<text x="{center}" y="153" text-anchor="middle" font-size="12">{share}</text>'
            )
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="850" height="{canvas}" viewBox="0 0 850 {canvas}" role="img" aria-labelledby="title desc">
  {LIGHT_THEME}
  <title id="title">{title}</title>
  <desc id="desc">Authored commits by local {axis}, America/Sao_Paulo. {', '.join(map(str, counts))}.</desc>
  <rect width="850" height="{canvas}" fill="#0d1117"/>
  <rect x="9.5" y="10.5" width="831" height="{canvas-25}" rx="4" fill="none" stroke="#30363d"/>
  <path d="M21 10.5H{177 if weekly else 152} M{552 if weekly else 589} {canvas-14.5}H832" stroke="#0d1117" stroke-width="15"/>
  <g font-family="monospace" font-size="13" fill="#8b949e">
    <text x="29" y="15" fill="#ffba18" font-weight="700">{title.lower()}</text>
    {"".join(bars)}
    <text x="831" y="{canvas-10}" text-anchor="end">{peak} · America/Sao_Paulo</text>
  </g>
</svg>
'''


(ROOT / 'assets/profile-commit-hours-full-axis.svg').write_text(
    render_commit_bars(commit_hours), encoding='utf-8'
)


def render_commit_distribution(title, rows, title_end):
    total = sum(count for _, count in rows)
    top = 10.5
    height = 34 + len(rows) * 21
    image_height = height + 25
    svg = [
        f'<rect x="9.5" y="{top}" width="831" height="{height}" rx="4" fill="none" stroke="#30363d"/>',
        f'<path d="M21 {top}H{title_end}" stroke="#0d1117" stroke-width="15"/>',
        f'<text x="29" y="{top + 5}" fill="#ffba18" font-weight="700">{title}</text>',
    ]
    for index, (label, count) in enumerate(rows):
        y = top + 28 + index * 21
        share = count / total if total else 0
        svg.extend([
            f'<text x="29" y="{y}" fill="#c9d1d9">{label}</text>',
            f'<text x="325" y="{y}" text-anchor="end" fill="#c9d1d9">{count:,} commits</text>',
            f'<rect x="353" y="{y - 10}" width="343" height="10" fill="#262e39"/>',
            f'<rect x="353" y="{y - 10}" width="{343 * share:.2f}" height="10" fill="#ffba18"/>',
            f'<text x="815" y="{y}" text-anchor="end" fill="#8b949e">{share:.2%}</text>',
        ])
    panel = '\n  '.join(svg)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="850" height="{image_height}" viewBox="0 0 850 {image_height}" role="img" aria-labelledby="title desc">
  {LIGHT_THEME}
  <title id="title">{title.capitalize()}</title>
  <desc id="desc">Authored commits grouped by local time in America/Sao_Paulo. Each bar uses a 0 to 100 percent scale.</desc>
  <rect width="850" height="{image_height}" fill="#0d1117"/>
  <g font-family="monospace" font-size="13">
  {panel}
  </g>
</svg>
'''


period_rows = [
    ('Morning (06–11)', sum(commit_hours[6:12])),
    ('Daytime (12–17)', sum(commit_hours[12:18])),
    ('Evening (18–23)', sum(commit_hours[18:24])),
    ('Night (00–05)', sum(commit_hours[:6])),
]
(ROOT / 'assets/profile-commit-distribution.svg').write_text(
    render_commit_distribution('commits by time of day', period_rows, 210), encoding='utf-8'
)
(ROOT / 'assets/profile-weekday-totals.svg').write_text(
    render_commit_bars(commit_weekdays, (
        'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'
    )), encoding='utf-8'
)


from authored_lines import aggregate_languages


def language_theme(palette):
    """Derive two accessible shades from each repository language color."""
    import colorsys

    rules = []
    for mode in ("light", "dark"):
        rules.append(f"  @media (prefers-color-scheme: {mode}) {{")
        for index, color in enumerate(palette):
            rgb = tuple(c / 255 for c in bytes.fromhex(color.lstrip("#")))
            hue, lightness, saturation = colorsys.rgb_to_hls(*rgb)
            if mode == "light":
                lightness *= .90
            for _ in range(101):
                shade = colorsys.hls_to_rgb(hue, lightness, saturation)
                linear = (c / 12.92 if c <= .04045 else ((c + .055) / 1.055)**2.4 for c in shade)
                luminance = sum(c * weight for c, weight in zip(linear, (.2126, .7152, .0722)))
                # Keep the bar at least 3:1 against its background.
                if mode == "light" and luminance > .28:
                    lightness = max(0, lightness - .01)
                elif mode == "dark" and luminance < .14:
                    lightness = min(1, lightness + .01)
                else:
                    break
            value = "".join(f"{round(c * 255):02x}" for c in shade)
            rules.append(f"    rect.language-{index} {{ fill: #{value} }}")
        rules.append("  }")
    return LIGHT_THEME.replace("</style>", "\n".join(rules) + "\n</style>")


def render_languages(totals, colors):
    total = sum(totals.values())
    if not total:
        raise ValueError('No authored additions returned. Keeping the previous chart.')
    rows = sorted(totals.items(), key=lambda item: (-item[1], item[0]))[:9]
    remaining = total - sum(size for _, size in rows)
    if remaining:
        rows.append(('Others', remaining))
    peak = max(size for _, size in rows)
    description = ', '.join(f'{name} {size / total:.2%}' for name, size in rows)
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="850" height="135" viewBox="0 0 850 135" role="img" aria-labelledby="title desc">',
        language_theme([colors.get(name, '#8b949e') for name, _ in rows]),
        '  <title id="title">Languages</title>',
        f'  <desc id="desc">{escape(description)}</desc>',
        '  <rect width="850" height="135" fill="#0d1117"/>',
        '  <rect x="9.5" y="10.5" width="831" height="110" rx="4" fill="none" stroke="#30363d"/>',
        '  <path d="M21 10.5H106 M684 120.5H832" stroke="#0d1117" stroke-width="15"/>',
        '  <g font-family="monospace" font-size="13">',
        '    <text x="29" y="15" fill="#ffba18" font-weight="700">languages</text>',
    ]
    for index, (name, size) in enumerate(rows):
        column, row = divmod(index, 5)
        x = 29 + 413 * column
        y = 41 + 16 * row
        fit = ' textLength="100" lengthAdjust="spacingAndGlyphs"' if len(name) > 12 else ''
        color = colors.get(name, '#8b949e')
        svg.extend([
            f'    <text x="{x}" y="{y}" fill="#c9d1d9"{fit}>{escape(name)}</text>',
            f'    <rect x="{x + 106}" y="{y - 5}" width="221" height="1" fill="#30363d"/>',
            f'    <rect x="{x + 106}" y="{y - 12.5}" width="{221 * size / peak:.2f}" height="16" fill="{color}" class="language-{index}"/>',
            f'    <text x="{x + 381}" y="{y}" text-anchor="end" fill="#a9b3be">{size / total:.2%}</text>',
        ])
    svg.extend([
        '    <text x="831" y="125" text-anchor="end" fill="#a9b3be">most used by lines</text>',
        '  </g>',
        '</svg>',
    ])
    return '\n'.join(svg) + '\n'


(ROOT / 'assets/profile-languages-contiguous.svg').write_text(
    render_languages(*aggregate_languages(owned, primary_authored)), encoding='utf-8'
)

from newstats import publish
publish(trend, ROOT, owned, primary_authored)

from city_month import render as render_month
for device in ("desktop", "mobile"):
    for tone in ("dark", "light"):
        svg = render_month(daily_commits, today, tone == "light", device == "mobile")
        ElementTree.fromstring(svg)
        (ROOT / "assets/commit-views" / f"skyline-{device}-{tone}.svg").write_text(svg, encoding="utf-8")

# Recheck visibility: an event can predate a transfer or a visibility change.
feed = list(recent.events(ACCOUNT))
names = sorted({e['repo']['name'] for e in feed})
visible = set()
for start in range(0, len(names), 50):
    fields = []
    for i, full_name in enumerate(names[start:start + 50]):
        owner, name = full_name.split('/', 1)
        fields.append(f'r{i}:repository(owner:{json.dumps(owner)},name:{json.dumps(name)})'
                      '{ nameWithOwner visibility }')
    result = graphql('query {' + ' '.join(fields) + '}', allow_missing=True)
    visible.update(r['nameWithOwner'] for r in result.values() if r and r['visibility'] == 'PUBLIC')
feed = [e for e in feed if e['repo']['name'] in visible]
overview.render(ROOT, LIGHT_THEME,
                (commits + external_commits, total_prs, issues, code_reviews),
                recent.grouped(feed, public_commits, now_utc))
