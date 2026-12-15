"""Count surviving nonblank lines by primary author in owned default branches."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
from subprocess import check_output

CACHE = Path.home() / '.cache/github-profile-stats/authored'
IGNORE = set('''.gradle .next .nuxt .venv __pycache__ bin build coverage dist generated
node_modules out pods target third_party third-party vendor vendors venv'''.split())
LANG = {
    ext: name for name, extensions in {
        'JavaScript':'js jsx mjs cjs', 'TypeScript':'ts tsx mts cts', 'Python':'py',
        'HTML':'html htm', 'CSS':'css', 'Java':'java', 'Objective-C':'m',
        'Objective-C++':'mm', 'Shell':'sh bash zsh', 'C':'c h', 'C++':'cc cpp cxx hpp hh',
        'QML':'qml', 'Rust':'rs', 'Swift':'swift', 'Go':'go', 'PHP':'php', 'Ruby':'rb',
        'CMake':'cmake', 'Kotlin':'kt kts', 'Vue':'vue', 'GLSL':'frag vert glsl',
        'Less':'less', 'SCSS':'scss', 'Sass':'sass', 'SQL':'sql', 'Lua':'lua',
        'C#':'cs', 'PowerShell':'ps1', 'VBScript':'vbs', 'Dart':'dart', 'XML':'xml',
    }.items() for ext in extensions.split()
}


def language(path):
    p = Path(path.lower())
    if IGNORE.intersection(p.parts) or re.search(
            r'\.(min|bundle|generated|gen|designer)\.|^next-env\.d\.ts$', p.name):
        return None
    return {'dockerfile':'Dockerfile', 'makefile':'Makefile', 'cmakelists.txt':'CMake'}.get(
        p.name, LANG.get(p.suffix[1:]))


def count_lines(blame, authors):
    count = 0
    mine = False
    for line in blame.split(b'\n'):
        if line.startswith(b'\t'):
            if mine and line.strip():
                count += 1
        elif re.match(rb'^[0-9a-f]{40} ', line):
            mine = line[:40].decode() in authors
    return count


def snapshot(repo, authors):
    branch = repo['defaultBranchRef']
    if not branch:
        return Counter()
    tip = branch['target']['oid']
    folder = CACHE / repo['id']
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)

    def git(*args):
        return check_output(['git', '-C', folder, *args], timeout=300)

    if not (folder / 'HEAD').exists():
        git('init', '-q', '--bare')
    if not (folder / 'refs/cache/current').exists() or git(
            'rev-parse', 'refs/cache/current').decode().strip() != tip:
        git('-c', 'credential.helper=!gh auth git-credential', 'fetch', '-q', '--no-tags',
            'https://github.com/' + repo['nameWithOwner'] + '.git', '+' + tip + ':refs/cache/current')
    eligible = authors.intersection(git('rev-list', tip).decode().splitlines())
    if not eligible:
        return Counter()
    key = sha256(Path(__file__).read_bytes() + tip.encode() + ''.join(sorted(eligible)).encode()).hexdigest()
    cache = folder / 'lines.json'
    if cache.exists():
        saved = json.loads(cache.read_text())
        if saved['key'] == key:
            return Counter(saved['counts'])
    counts = Counter()
    for entry in git('ls-tree', '-rz', tip).split(b'\0'):
        if not entry.startswith(b'100'):
            continue
        path = entry.split(b'\t', 1)[1].decode(errors='surrogateescape')
        lang = language(path)
        if lang:
            data = git('blame', '--root', '-w', '--porcelain', tip, '--', path)
            n = count_lines(data, eligible)
            if n:
                counts[lang] += n
    tmp = cache.with_suffix('.tmp')
    tmp.write_text(json.dumps(dict(key=key, counts=counts)))
    tmp.replace(cache)
    return counts


def aggregate_languages(repos, authors):
    CACHE.mkdir(mode=0o700, parents=True, exist_ok=True)
    colors = {item['name']: item['color'] or '#8b949e'
              for repo in repos for item in repo['languages']['nodes']}
    totals = Counter()
    with ThreadPoolExecutor(max_workers=3) as pool:
        for counts in pool.map(lambda r: snapshot(r, authors), repos):
            totals.update(counts)
    return totals, colors
