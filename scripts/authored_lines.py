"""Count historical source additions by primary author across owned branches."""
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


def additions(data):
    counts = Counter()
    fields = iter(data.split(b'\0'))
    for entry in fields:
        if not entry:
            continue
        added, _, path = entry.split(b'\t', 2)
        if not path:  # -z emits old and new paths separately for renames
            next(fields)
            path = next(fields)
        if added.isdigit() and int(added):
            name = language(path.decode(errors='surrogateescape'))
            if name:
                counts[name] += int(added)
    return counts


def count_commits(folder, authors):
    # No merge diffs. Each reachable commit is assigned once by the history walk.
    data = check_output(['git', '-C', folder, 'diff-tree', '--stdin', '--root',
                         '-r', '-M', '--no-commit-id', '--numstat', '-z'],
                        input=''.join(oid + '\n' for oid in sorted(set(authors))).encode(),
                        timeout=300)
    return additions(data)


def snapshot(repo, authors):
    eligible = authors.get(repo['id'])
    if not eligible:
        return Counter()
    folder = CACHE / repo['id']
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    key = sha256(Path(__file__).read_bytes() + ''.join(sorted(eligible)).encode()).hexdigest()
    cache = folder / 'additions.json'
    if cache.exists():
        saved = json.loads(cache.read_text())
        if saved['key'] == key:
            return Counter(saved['counts'])
    if not (folder / 'HEAD').exists():
        check_output(['git', 'init', '-q', '--bare', folder])
    check_output(['git', '-C', folder, '-c', 'credential.helper=!gh auth git-credential',
                  'fetch', '-q', '--no-tags', '--prune',
                  'https://github.com/' + repo['nameWithOwner'] + '.git',
                  '+refs/heads/*:refs/heads/*'], timeout=300)
    counts = count_commits(folder, eligible)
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
