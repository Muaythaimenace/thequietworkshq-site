"""Notify IndexNow of changed public pages and genuine removals, after deployment."""
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from xml.etree import ElementTree

HOST = 'thequietworkshq.com'
SITE = 'https://' + HOST + '/'
ENDPOINT = 'https://api.indexnow.org/indexnow'
KEY = '69ed56dc651dc75089b5433acd84624f'
SITEMAP = '{http://www.sitemaps.org/schemas/sitemap/0.9}'
ROUTE = re.compile(r'(?:[a-z0-9-]+/)*')


class Instructions(HTMLParser):
    def __init__(self, body):
        super().__init__()
        self.excluded = False
        self.canonical = []
        self.feed(body.decode('utf-8'))
        self.close()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'meta' and a.get('name', '').lower() in ('robots', 'bingbot', 'googlebot'):
            self.excluded |= bool(set(re.split(r'[,\s]+', a.get('content', '').lower())) & {'none', 'noindex'})
        if tag == 'link' and 'canonical' in a.get('rel', '').lower().split():
            self.canonical.append(a.get('href'))


def routes(xml):
    tree = ElementTree.fromstring(xml)
    if tree.tag != SITEMAP + 'urlset':
        raise ValueError('Expected the website sitemap')
    result = {}
    for node in tree.findall(SITEMAP + 'url'):
        loc = node.findtext(SITEMAP + 'loc', '')
        route = loc.removeprefix(SITE)
        if not loc.startswith(SITE) or not ROUTE.fullmatch(route) or route in result:
            raise ValueError('Unknown or repeated sitemap location')
        result[route] = route + 'index.html'
    if '' not in result:
        raise ValueError('Missing homepage in sitemap')
    return result


def select(old, new, changed, read):
    """A former member leaving the sitemap gets one removal notification."""
    affected = {}
    for route, name in new.items():
        if route in old and name not in changed:
            continue
        body = read(name)
        if not body:
            raise ValueError('Missing sitemap page: ' + name)
        page = Instructions(body)
        if page.excluded or page.canonical != [SITE + route]:
            raise ValueError('Conflicting sitemap page: ' + name)
        affected[route] = body
    destinations = {SITE + target for target in new}
    for route in sorted(old.keys() - new.keys()):
        body = read(old[route])
        if body is None:
            affected[route] = None
            continue
        page = Instructions(body)
        # A formerly translated edition can revert to its English canonical URL.
        moved = len(page.canonical) == 1 and page.canonical[0] in destinations
        if page.excluded or moved:
            affected[route] = body
    return affected


def git(*args):
    return subprocess.check_output(['git', *args])


def changed_pages():
    base = os.environ.get('PREVIOUS_COMMIT') or git('rev-parse', 'HEAD^').decode().strip()
    if not re.fullmatch('[a-f0-9]{40}', base):
        raise ValueError('Expected a Git revision')
    previous, changed = {}, set()
    if base != '0' * 40:
        if git('ls-tree', '--name-only', base, '--', 'sitemap.xml').strip():
            previous = routes(git('show', base + ':sitemap.xml'))
        changed = set(git('diff', '--no-renames', '--name-only', '-z', base, 'HEAD', '--',
                          '*.html').decode('utf8').split('\0'))
    def read(name):
        path = Path(name)
        if path.resolve() != Path.cwd() / path:
            raise ValueError('Indirect website file')
        return path.read_bytes() if path.is_file() else None
    return select(previous, routes(read('sitemap.xml')), changed, read)


def deployed(item):
    route, body = item
    url = SITE + route
    try:
        with urlopen(Request(url, headers={'User-Agent': 'The Quiet Works publication check',
                                           'Accept-Encoding': 'identity'}), timeout=12) as response:
            return (response.status == 200 and response.geturl() == url and body is not None
                    and response.read(len(body) + 1) == body)
    except HTTPError as exc:
        return body is None and exc.code in (404, 410) and exc.geturl() == url
    except OSError:
        return False


def wait_for_pages(pages):
    pending = list(pages.items())
    with ThreadPoolExecutor(max_workers=4) as pool:
        for delay in (0, 20, 40, 70, 120, 180, 210):
            if delay:
                time.sleep(delay)
            pending = [item for item, ok in zip(pending, pool.map(deployed, pending)) if not ok]
            if not pending:
                return
            print(len(pending), 'published URLs pending', flush=True)
    raise RuntimeError('Publication incomplete, notification withheld. Check Pages and retry.')


def submit(pages):
    if not pages:
        return
    if Path(KEY + '.txt').read_text('ascii').strip() != KEY:
        raise ValueError('IndexNow verification file mismatch')
    urls = [SITE + route for route in sorted(pages)]
    for start in range(0, len(urls), 10000):
        group = urls[start:start + 10000]
        data = json.dumps({'host': HOST, 'key': KEY, 'keyLocation': SITE + KEY + '.txt',
                           'urlList': group}).encode('utf8')
        request = Request(ENDPOINT, data, {'Content-Type': 'application/json; charset=utf-8'})
        with urlopen(request, timeout=30) as response:
            if response.status not in (200, 202):
                raise RuntimeError('IndexNow HTTP ' + str(response.status))
            print('IndexNow', response.status, len(group), 'URLs')
            print('\n'.join(group))


def main(send=False):
    pages = changed_pages()
    print(len(pages), 'changed sitemap pages or removals')
    if not pages or not send:
        return
    wait_for_pages(pages)
    submit(pages)


if __name__ == '__main__':
    if sys.argv[1:] not in ([], ['--send']):
        raise SystemExit('Expected no arguments for checks or --send to notify')
    main(sys.argv[1:] == ['--send'])
