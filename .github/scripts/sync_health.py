"""Shared incident clock for the two serialized website workflows.

The cache carries only bounded counters, timestamps and a notification latch.
It is never a source of video IDs, filenames, HTML or images.
"""
from datetime import datetime, timezone
from http.client import IncompleteRead
import json
import os
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.request import build_opener, HTTPRedirectHandler, Request

RETRYABLE = {408, 429, 500, 502, 503, 504}
CHECKS = {'feature': {'long', 'poster'}, 'thumbnails': {'long', 'short', 'covers'}}
SOURCES = set.union(*CHECKS.values())
STATE = Path('.github/.youtube-sync-health.json')
HOUR = 3600
MIN_CHECKS = 3


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def temporary(exc, url):
    if isinstance(exc, HTTPError):
        return exc.url == url and exc.code in RETRYABLE
    return isinstance(exc, (URLError, TimeoutError, ConnectionError, IncompleteRead))


def playlist(url):
    """Return None only after all three attempts hit transient transport errors."""
    opener = build_opener(NoRedirect)
    for delay in (0, 3, 6):
        if delay:
            time.sleep(delay)
        try:
            req = Request(url, headers={'User-Agent': 'The Quiet Works website sync',
                                         'Cache-Control': 'no-cache'})
            with opener.open(req, timeout=15) as response:
                data = response.read(2_000_001)
                if (response.status != 200 or response.url != url or not data
                        or len(data) > 2_000_000):
                    raise ValueError('Invalid playlist response')
                return data
        except (OSError, IncompleteRead) as exc:
            if not temporary(exc, url):
                raise
            print('YouTube playlist request:', getattr(exc, 'code', type(exc).__name__))
    return None


def observe(results):
    """Only include sources actually checked. Missing checks cannot clear an outage."""
    if os.getenv('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf8') as out:
            out.write('observed=' + json.dumps(results, separators=(',', ':')) + '\n')


def update(state, observed, now):
    active = dict(state.get('active', {}))
    if (not active.keys() <= SOURCES or type(state.get('alerted', False)) is not bool
            or any(not isinstance(v, list) or len(v) != 2 or
                   any(type(i) is not int for i in v) or
                   not (0 < v[0] <= now + 300 and 1 <= v[1] <= MIN_CHECKS)
                   for v in active.values())):
        raise ValueError('Invalid saved YouTube incident state')
    for source, good in observed.items():
        if good:
            active.pop(source, None)
    # Re-arm when every affected source has positively recovered.
    alerted = bool(active and state.get('alerted'))
    for source, good in observed.items():
        if not good:
            start, count = active.get(source, (now, 0))
            active[source] = [start, min(count + 1, MIN_CHECKS)]
    due = [k for k, (start, count) in active.items()
           if now - start >= HOUR and count >= MIN_CHECKS]
    notify = bool(due and not alerted)
    result = {'active': active, 'alerted': alerted or notify} if active else {}
    return result, notify


def main():
    workflow = os.environ['SYNC_KIND']
    observed = json.loads(os.environ['SYNC_OBSERVED'])
    # Before the first episode the playlist can be checked but no cover exists.
    # Only the explicit waiting page permits the successful feed-only result.
    opening = (workflow == 'feature' and observed == {'long': True}
               and '<!-- opening:awaiting-first-episode -->' in Path('index.html').read_text('utf8'))
    if (not isinstance(observed, dict) or not observed
            or any(type(v) is not bool for v in observed.values())
            or (set(observed) != CHECKS[workflow]
                and not opening and not (workflow == 'feature' and observed == {'long': False}))):
        raise ValueError('Missing or invalid website sync result')
    if STATE.is_symlink() or STATE.resolve() != Path.cwd() / STATE:
        raise ValueError('Unsafe incident path')
    state = json.loads(STATE.read_text('utf8')) if STATE.exists() else {}
    now = int(time.time())
    next_state, notify = update(state, observed, now)
    active = next_state.get('active', {})
    with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf8') as out:
        if state != next_state:
            STATE.write_text(json.dumps(next_state, sort_keys=True), encoding='utf8')
            print('changed=yes', file=out)
        if notify:
            print('notify=yes', file=out)
    lines = ['### Website YouTube sync']
    if active:
        for k, (start, count) in sorted(active.items()):
            stamp = datetime.fromtimestamp(start, timezone.utc).isoformat()
            lines.append(f'- {k}: unavailable since {stamp}, {count}+ checks.')
        if notify:
            lines.append('First alert after at least three failed checks spanning an hour.')
        elif next_state['alerted']:
            lines.append('Already reported. Waiting for recovery without a repeat notification.')
        else:
            lines.append('Waiting for three failed checks spanning at least one hour.')
        print('::warning::YouTube sync incomplete. Last verified content retained. See job summary.')
    else:
        lines.append('All outstanding checks recovered.' if state else 'No outstanding failures.')
    with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf8') as summary:
        print('\n'.join(lines), file=summary)


if __name__ == '__main__':
    main()
