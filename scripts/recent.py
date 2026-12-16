"""Recent public GitHub activity. Keep titles, bodies and branch names out of the SVG."""
from datetime import datetime, timedelta
from http.client import HTTPException
from itertools import groupby
import json
import os
from time import sleep
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def _page(request):
    for attempt in range(3):
        try:
            with urlopen(request, timeout=20) as response:
                return json.load(response)
        except HTTPError as error:
            if error.code not in (408, 429, 500, 502, 503, 504) or attempt == 2:
                raise
        except (OSError, HTTPException, json.JSONDecodeError):
            if attempt == 2:
                raise
        sleep(2 ** attempt)


def _public(event):
    repo = event.get('repo') or {}
    return (event.get('public') is True and repo.get('name') and not repo.get('private')
            and repo.get('visibility', 'public') in ('PUBLIC', 'public'))


def events(account):
    headers = {'User-Agent': 'ProfileActivity'}
    if token := os.getenv('GH_TOKEN'):
        headers['Authorization'] = 'Bearer ' + token
    seen = set()
    for page in range(1, 4):
        url = f'https://api.github.com/users/{account}/events/public?per_page=100&page={page}'
        batch = _page(Request(url, headers=headers))
        for event in batch:
            if (_public(event) and event['actor']['login'].casefold() == account.casefold()
                    and event['id'] not in seen):
                seen.add(event['id'])
                yield event
        if len(batch) < 100:
            break


def describe(event):
    p, kind = event.get('payload') or {}, event['type']
    action = p.get('action', '')
    if kind in ('IssuesEvent', 'IssueCommentEvent', 'PullRequestEvent',
                'PullRequestReviewEvent', 'PullRequestReviewCommentEvent'):
        issue = p.get('issue') or {}
        pr = p.get('pull_request') or {}
        is_pr = (kind.startswith('PullRequest') or issue.get('pull_request') is not None
                 or '/pull/' in (issue.get('html_url') or ''))
        number = issue.get('number') if issue else pr.get('number', p.get('number'))
        if type(number) is not int or number <= 0:
            return None
        if kind.endswith('CommentEvent'):
            if action and action != 'created':
                return None
            action = 'commented'
        elif kind == 'PullRequestReviewEvent':
            if action not in ('', 'created', 'submitted'):
                return None
            action = 'reviewed'
        elif action == 'closed' and pr.get('merged') is True:
            action = 'merged'
        elif action not in ('opened', 'reopened', 'closed', 'merged', 'edited', 'assigned',
                            'unassigned', 'labeled', 'unlabeled', 'locked', 'unlocked',
                            'transferred', 'pinned', 'unpinned', 'ready_for_review',
                            'converted_to_draft'):
            return None
        return ('PR' if is_pr else 'issue', action, number)
    if kind in ('CreateEvent', 'DeleteEvent'):
        ref = p.get('ref_type')
        if ref in ('branch', 'tag', 'repository'):
            return (ref, 'created' if kind == 'CreateEvent' else 'deleted', None)
        return None
    label = {'ForkEvent': 'fork', 'WatchEvent': 'star', 'ReleaseEvent': 'release',
             'DiscussionEvent': 'discussion', 'DiscussionCommentEvent': 'discussion comment',
             'GollumEvent': 'wiki edit', 'PublicEvent': 'publication', 'MemberEvent': 'member update',
             'CommitCommentEvent': 'commit comment'}.get(kind)
    return (label, '', None) if label else None


def grouped(feed, commits, now):
    """Merge the public feed and public authored commits before grouping adjacent actions."""
    rows = []
    cutoff = now - timedelta(days=30)
    seen = set()
    for event in feed:
        if not _public(event):
            continue
        item = describe(event)
        if not item:
            continue
        when = datetime.fromisoformat(event['created_at'])
        if not cutoff <= when <= now:
            continue
        # Pagination can overlap. Separate comments on the same issue still count.
        payload = event.get('payload') or {}
        obj = payload.get('comment') or payload.get('review') or {}
        key = (event['type'], obj['id']) if obj.get('id') else ('event', event.get('id'))
        if key[1] is not None:
            if key in seen:
                continue
            seen.add(key)
        rows.append((when, event['repo']['name'], *item))
    # Push events are batches. Only the caller's public commit history supplies OIDs.
    for when, repo, oid in commits:
        if oid and cutoff <= when <= now and ('commit', oid) not in seen:
            seen.add(('commit', oid))
            rows.append((when, repo, 'commit', '', oid))
    rows.sort(key=lambda row: row[0], reverse=True)
    return [list(items) for _, items in groupby(rows, key=lambda row: (row[1].casefold(), *row[2:4]))]


def summary(group, compact=False):
    _, _, kind, action, number = group[0]
    n = len(group)
    subject = 'Issue' if kind == 'issue' else kind
    if action in ('commented', 'reviewed'):
        noun, prep = ('comment', 'on') if action == 'commented' else ('review', 'of')
        noun += 's' if n > 1 else ''
        if all(row[4] == number for row in group):
            prefix = noun.capitalize() if n == 1 else f'{n} {noun}'
            title = f'{prefix} {prep} {kind} #{number}'
            if not compact or len(title) <= 21:
                return title
            label = f'{subject} #{number}'
            short = f'{label} {noun}' if n == 1 else f'{label}, {n} {noun}'
            if len(short) <= 21:
                return short
        return f'{n} {kind} {noun}'
    if kind in ('issue', 'PR'):
        n = len({row[4] for row in group})
        action = action.replace('_', ' ')
        if n == 1:
            title = f'{subject} #{number} {action}'
            if not compact or len(title) <= 21:
                return title
        if compact:
            action = {'converted to draft': 'drafted', 'ready for review': 'ready',
                      'transferred': 'moved'}.get(action, action)
    if compact:
        kind = {'discussion comment': 'reply', 'repository': 'repo'}.get(kind, kind)
    plural = {'branch': 'branches', 'repository': 'repositories', 'reply': 'replies'}.get(kind, kind + 's')
    return f'{n} {kind if n == 1 else plural} {action}'.strip()
