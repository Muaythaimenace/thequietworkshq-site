"""Keep the video, article and featured posters in sync with public YouTube artwork."""
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from xml.etree import ElementTree as ET
from hashlib import sha256
import featured as home
import sync_health
from io import BytesIO
from html import escape
from episode_seo import dated_sitemap
import json
from pathlib import Path
import re
import sys
import time
from urllib.request import Request, build_opener, HTTPRedirectHandler

from PIL import Image, ImageChops, ImageStat

SITE = 'https://thequietworkshq.com/'
MAX_BYTES = 8_000_000


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def get(url):
    request = Request(url, headers={'User-Agent': 'The Quiet Works thumbnail check',
                                    'Cache-Control': 'no-cache'})
    for attempt in range(3):
        try:
            with build_opener(NoRedirect).open(request, timeout=12) as response:
                data = response.read(MAX_BYTES + 1)
                if response.status != 200 or not data or len(data) > MAX_BYTES:
                    raise ValueError('invalid response')
                return data
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


INDEX = 'thumbs.json'
EXCLUDED = home.EXCLUDED | {'VwMjJgLD05A'}  # Custom illustrated About trailer
TYPES = {'long': 'UULF', 'short': 'UUSH'}
CARD_ID = re.compile(r'<div class="yt" data-yt="([\w-]{11})"[^>]*>\s*<img [^>]*src="(?:\.\./)?img/v/featured\.webp\?v=([a-f0-9]{16})"')
OUTPUTS = {'long': ('640.webp', '960.webp', '1280.webp', '1280.jpg'),
           'short': ('270.webp', '540.webp')}


def local(name):
    path = Path(name)
    if path.is_absolute() or '..' in path.parts or path.resolve() != Path.cwd() / path:
        raise ValueError('Unsafe destination: '+name)
    if path.exists() and (not path.is_file() or path.stat().st_nlink != 1):
        raise ValueError('Indirect file: '+name)
    return path


def destinations(name, kind):
    result = {}
    for suffix in OUTPUTS[kind]:
        width = int(suffix.split('.')[0])
        height = width * 16 // 9 if kind == 'short' else width * 9 // 16
        result[name[:-8] + suffix] = (width, height)
    return result


def register(video, kind):
    digest = sha256(video.encode('ascii')).hexdigest()[:8]
    stem = 'short' if kind == 'short' else 'youtube'
    suffix = OUTPUTS[kind][-1]
    return dict(id=video, kind=kind, img=f'img/v/{stem}-{video}-{digest}-{suffix}')


def variants(row):
    video, kind, name = row['id'], row['kind'], row['img']
    if not home.ID.fullmatch(video) or kind not in TYPES or video in EXCLUDED:
        raise ValueError('Invalid video identity')
    if kind == 'short':
        ok = re.fullmatch(r'img/v/short-' + re.escape(video) + r'-[a-f0-9]{8}-540\.webp', name)
    else:
        ok = (name == register(video, kind)['img'] or
              re.fullmatch(r'img/v/(?!article-|youtube-)[a-z0-9-]+-[a-f0-9]{8}-1280\.jpg', name))
    if not ok:
        raise ValueError('Unrecognized thumbnail path')
    return destinations(name, kind)


def parse_feed(raw, kind, now, *, details=None):
    if len(raw) > 2_000_000 or b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
        raise ValueError('Invalid feed')
    feed = ET.fromstring(raw)
    playlist = TYPES[kind] + home.CHANNEL[2:]
    if (feed.tag != home.ATOM+'feed' or feed.findtext(home.YT+'channelId') != home.CHANNEL
            or feed.findtext(home.YT+'playlistId') != playlist):
        raise ValueError('Unexpected YouTube playlist')
    videos = []
    for entry in feed.findall(home.ATOM+'entry'):
        video = entry.findtext(home.YT+'videoId', '')
        link = entry.find(home.ATOM+'link[@rel="alternate"]')
        allowed = {home.WATCH+video}
        if kind == 'short':
            allowed.add('https://www.youtube.com/shorts/'+video)
        if (not home.ID.fullmatch(video) or entry.findtext(home.YT+'channelId') != home.CHANNEL
                or link is None or link.get('href') not in allowed):
            raise ValueError('Video identity mismatch')
        title = entry.findtext(home.ATOM+'title', '').strip()
        description = entry.findtext(home.MEDIA+'group/'+home.MEDIA+'description', '')
        published = datetime.fromisoformat(entry.findtext(home.ATOM+'published','').replace('Z','+00:00'))
        if (not home.permitted(video, published) or video in EXCLUDED or not title or published > now or home.is_channel_trailer(title, description)
                or (kind == 'long' and re.search(r'(?i)(?:^|\s)#shorts?\b', title))):
            continue
        if details is not None:
            details[video]={'title': ' '.join(title.split())[:250],
                            'published':published.astimezone(timezone.utc).isoformat()}
        videos.append(video)
    if not videos:
        raise home.NothingPublic('Empty eligible playlist')
    return videos


def load_rows():
    rows = json.loads(local(INDEX).read_bytes())
    if not isinstance(rows,list) or len(rows) != len({r['id'] for r in rows}):
        raise ValueError('Empty or duplicate thumbnail catalog')
    for row in rows:
        variants(row)
        if not home.permitted(row['id'], datetime.fromisoformat(row['published'])):
            raise ValueError('Retired catalog entry')
    return rows


def homepages():
    pages, ids = {}, set()
    for lang in home.PAGES:
        name = 'index.html' if lang == 'en' else lang+'/index.html'
        data = local(name).read_bytes().decode('utf8')
        found = CARD_ID.findall(data)
        if data.count(home.WAITING) == data.count(home.END_WAITING) == 1 and not found:
            ids.add(None)
            pages[name] = (data, None)
            continue
        if len(found) != 1 or home.WAITING in data or not home.ID.fullmatch(found[0][0]):
            raise ValueError('Unrecognized feature in '+name)
        ids.add(found[0][0])
        pages[name] = (data, found[0][1])
    if len(ids) != 1 or ids & EXCLUDED:
        raise ValueError('Homepage video identities disagree')
    return ids.pop(), pages


def article_paths():
    """Identify ownership by the embedded video, never by translated titles or ordering."""
    links = {}
    for lang in home.PAGES:
        prefix = '' if lang == 'en' else lang+'/'
        for item in json.loads(local(prefix+'search-index.json').read_bytes()):
            url = item['u']
            if not url.startswith(prefix+'blog/'):
                continue
            if not re.fullmatch(prefix+r'blog/[a-z0-9-]+/', url):
                raise ValueError('Invalid article URL')
            head = local(url+'index.html').read_text('utf8').split('</head>',1)[0]
            ids = re.findall(r'<meta property="og:video" content="https://www.youtube.com/embed/([A-Za-z0-9_-]{11})"', head)
            if not ids:
                continue  # Text-only story.
            if len(ids) != 1:
                raise ValueError('Ambiguous video in '+url)
            video = ids[0]
            for path in [item.get('i',''), *re.findall(r'img/v/article-[a-z0-9-]+-[a-f0-9]{8}-1280\.jpg', head)]:
                if not path.startswith('img/v/article-'):
                    continue
                if not re.fullmatch(r'img/v/article-[a-z0-9-]+-[a-f0-9]{8}-(?:640\.webp|1280\.jpg)', path):
                    raise ValueError('Unknown article poster format')
                for name, size in destinations(path, 'long').items():
                    if links.setdefault(name, (video, size))[0] != video:
                        raise ValueError('Two videos claim '+name)
    return links


def inventory(rows, aliases, feature):
    by_id, used = {}, set()
    for row in rows:
        video = row['id']
        files = variants(row)
        if row['kind'] == 'long':
            files.update({k: v[1] for k,v in aliases.items() if v[0] == video})
            if video == feature:
                files[home.COVER.as_posix()] = (1280, 720)
        if used.intersection(files) or video in by_id:
            raise ValueError('Conflicting image ownership')
        for name in files:
            local(name)
        used.update(files)
        by_id[video] = files
    return by_id


def read_image(raw, fmt, size=None):
    with Image.open(BytesIO(raw), formats=(fmt,)) as im:
        if im.width * im.height > 20_000_000 or getattr(im, 'is_animated', False):
            raise ValueError('invalid image dimensions or animation')
        if size and im.size != size:
            raise ValueError('wrong local size')
        image = im.convert('RGB')
    image.info.clear()
    return image


def youtube(video, name, portrait=False):
    image = read_image(get(f'https://i.ytimg.com/vi/{video}/{name}.jpg'), 'JPEG')
    w, h = image.size
    target = 9 / 16 if portrait else 16 / 9
    if min(w, h) < (540 if portrait else 720) or abs(w / h - target) > .004:
        raise ValueError('missing high-resolution cover or incorrect orientation')
    if max(ImageStat.Stat(image.resize((64, 64))).stddev) < 6:
        raise ValueError('blank cover')
    return image


def difference(a, b):
    # Downsample before comparing to ignore ordinary JPEG/WebP compression noise.
    size = (90, 160) if a.width < a.height else (160, 90)
    delta = ImageChops.difference(a.resize(size), b.resize(size))
    return sum(ImageStat.Stat(delta).mean) / 3


def source(row):
    video = row['id']
    wide = youtube(video, 'maxresdefault')
    if row['kind'] == 'short':
        main = youtube(video, 'sardefault', portrait=True)
        # Cross-check the vertical cover against the center of YouTube's player poster.
        width = round(wide.height * 9 / 16)
        x = (wide.width - width) // 2
        witness = wide.crop((x, 0, x + width, wide.height))
    else:
        main = wide
        witness = youtube(video, 'hq720')
    if difference(main, witness) > 4:
        raise ValueError('YouTube renditions disagree; retry later')
    return main


def changes(row, paths):
    image = source(row)
    todo, encoded = {}, {}
    for name, size in paths.items():
        fmt = 'JPEG' if name.endswith('.jpg') else 'WEBP'
        path = local(name)
        old = path.read_bytes() if path.exists() else b''
        scaled = image.resize(size, Image.Resampling.LANCZOS)
        if old:
            try:
                current = read_image(old, fmt, size)
                if difference(current, scaled) < 1.5:
                    continue
            except (OSError, ValueError, Image.DecompressionBombError):
                pass  # Repair damaged or incorrectly sized local images.
        key = (size, fmt)
        if key not in encoded:
            out = BytesIO()
            scaled.save(out, format=fmt, quality=90,
                        **({'optimize': True} if fmt == 'JPEG' else {'method': 5}))
            data = out.getvalue()
            if len(data) > 900_000 or difference(read_image(data, fmt, size), scaled) > 3:
                raise ValueError('Encoded cover failed quality check')
            encoded[key] = data
        if encoded[key] != old:
            todo[name] = encoded[key]
    return todo


def page_changes(pages, poster):
    digest = sha256(poster).hexdigest()[:16]
    output = {}
    for name, (html, old) in pages.items():
        if old != digest:
            new = CARD_ID.sub(lambda m: m[0].replace('?v='+old, '?v='+digest), html, count=1)
            if new == html:
                raise ValueError('Missing featured poster URL in '+name)
            output[name] = new.encode('utf8')
    return output


def video_pages():
    return [('' if lang == 'en' else lang + '/') + 'videos/index.html' for lang in home.PAGES]


def short_list(rows, now):
    """Use only approved registrations. Never surface a future or retired upload."""
    chosen = []
    for row in rows:
        if row['kind'] != 'short':
            continue
        variants(row)
        stamp = datetime.fromisoformat(row['published'].replace('Z', '+00:00'))
        if not home.permitted(row['id'], stamp) or stamp > now:
            continue
        if not isinstance(row['title'], str) or not row['title'].strip():
            raise ValueError('Short missing its public title')
        chosen.append((stamp, row))
    return [row for _, row in sorted(chosen, key=lambda pair: pair[0], reverse=True)]


SHORT_TITLES = json.loads(Path(__file__).with_name('short_titles.json').read_bytes())


def short_title(row, name):
    """An edition belongs to a public ID and the exact title it was translated from."""
    translations = SHORT_TITLES.get(row['id'], {})
    language = name.split('/')[0]
    if language in home.PAGES and translations.get('en') == row['title']:
        title = translations.get(language)
        if isinstance(title, str) and title.strip():
            return language, title
    return 'en', row['title']


def render_shorts(html, name, shorts):
    if name not in video_pages() or 'data-gallery="videos"' not in html:
        raise ValueError('Unknown video gallery')
    root = '../' * name.count('/')
    items = []
    for row in shorts:
        variants(row)
        if row['kind'] != 'short':
            raise ValueError('Unrecognized Short')
        lang, title = short_title(row, name)
        large = root + row['img']
        small = large.removesuffix('540.webp') + '270.webp'
        items.append(f'<a class="clip" id="short-{row["id"]}" href="https://www.youtube.com/shorts/{row["id"]}" '
                     f'target="_blank" rel="noopener noreferrer"><img src="{large}" '
                     f'srcset="{small} 270w, {large} 540w" sizes="(max-width: 600px) 45vw, 240px" '
                     f'width="540" height="960" loading="lazy" decoding="async" alt="">'
                     f'<span lang="{lang}">{escape(title)}</span></a>')
    pattern = (r'<section(?: hidden)? data-short-list>(<h2 class="sec-h">[^<]+</h2>)'
               r'<div class="clips" data-clips>.*?</div></section>')
    hidden = '' if items else ' hidden'
    out, count = re.subn(pattern, lambda m: '<section' + hidden + ' data-short-list>' + m[1] +
                         '<div class="clips" data-clips>' + ''.join(items) + '</div></section>',
                         html, flags=re.S)
    if count != 1:
        raise ValueError('Missing or repeated Shorts list in ' + name)
    return out


def search_indexes():
    return [name.removesuffix('videos/index.html') + 'search-index.json' for name in video_pages()]


def with_shorts(raw, name, shorts):
    """Append the approved gallery to site search. Preserve the article and topic records."""
    if name not in search_indexes():
        raise ValueError('Unknown search index')
    place = name.removesuffix('search-index.json') + 'videos/#'
    original = json.loads(raw)
    if not isinstance(original, list):
        raise ValueError('Expected the site search index')
    kept = []
    for entry in original:
        if 'shortId' not in entry:
            kept.append(entry)
        elif (entry.get('id') != 'short-'+entry['shortId'] or entry.get('u') != place+entry['id']):
            raise ValueError('Unrecognized Short search entry')
    seen = {entry['id'] for entry in kept}
    for row in shorts:
        variants(row)
        key = 'short-' + row['id']
        if row['kind'] != 'short' or key in seen:
            raise ValueError('Conflicting Short search entry')
        seen.add(key)
        lang, title = short_title(row, name)
        kept.append({'id':key, 'shortId':row['id'], 't':title, 'lang':lang,
                     **({'k': row['title']} if lang != 'en' else {}),
                     'u':place+key, 'c':'YouTube Shorts', 'i':row['img']})
    if kept == original:
        return raw
    return (json.dumps(kept,ensure_ascii=False,separators=(',',':'))+'\n').encode('utf8')


def gallery_updates(rows, now):
    shorts = short_list(rows, now)
    missing = [r['id'] for r in shorts
               if any(short_title(r, lang + '/')[0] != lang for lang in home.PAGES)]
    if missing:
        print('::warning::Missing or outdated site titles for Shorts: ' + ', '.join(missing))
    updates = {}
    for row in shorts:
        if not all(local(file).is_file() for file in variants(row)):
            raise ValueError('Missing verified Short artwork')
    for name in video_pages():
        before = local(name).read_text('utf8')
        after = render_shorts(before, name, shorts)
        if after != before:
            updates[name] = after.encode('utf8')
    for name in search_indexes():
        before = local(name).read_bytes()
        after = with_shorts(before, name, shorts)
        if after != before:
            updates[name] = after
    return updates


def sync():
    rows = load_rows()
    aliases = article_paths()
    feature, pages = homepages()
    known = {r['id']: r['kind'] for r in rows}
    failed, candidates, details = [], {}, {}
    now = datetime.now(timezone.utc)
    for kind, prefix in TYPES.items():
        url = 'https://www.youtube.com/feeds/videos.xml?playlist_id='+prefix+home.CHANNEL[2:]
        feed = home.playlist_if_started(url, empty=kind not in known.values() and (kind=='short' or feature is None))
        if feed == b'':
            continue
        if feed is None:
            failed.append(kind+' feed')
            print(f'::warning::Unable to check {kind} playlist. Retaining existing registrations.')
            continue
        # A malformed feed or identity mismatch is an integrity error, not an outage.
        try:
            ids = parse_feed(feed, kind, now, details=details)
        except home.NothingPublic:
            continue
        for video in ids:
            if known.get(video, kind) != kind or candidates.get(video, kind) != kind:
                raise ValueError('Conflicting orientation for '+video)
            if video not in known:
                candidates[video] = kind
    for video in ({feature} | {v[0] for v in aliases.values()}) - {None}:
        if known.get(video, candidates.get(video)) != 'long':
            raise ValueError('Unregistered or conflicting site video: '+video)
    additions = [{**register(k, v), **details[k]} for k, v in sorted(candidates.items())]
    all_rows = rows + additions
    files = inventory(all_rows, aliases, feature)

    def prepare(row):
        try:
            return changes(row, files[row['id']])
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            print(f"::warning::Retained {row['id']} ({type(exc).__name__}: {str(exc)[:100]}). Will retry.")
            return None

    updated, new, revised = [], [], False
    with ThreadPoolExecutor(max_workers=4) as pool:
        for row, todo in zip(all_rows, pool.map(prepare, all_rows)):
            video = row['id']
            if todo is None:
                failed.append(video)
                continue
            if video == feature:
                poster = todo.get(home.COVER.as_posix()) or home.COVER.read_bytes()
                todo.update(page_changes(pages, poster))
            if video not in known:
                new.append(row)
            elif video in details and row['kind'] == 'short' and row['title'] != details[video]['title']:
                row['title'] = details[video]['title']
                revised = True
            for name, data in todo.items():
                local(name).parent.mkdir(exist_ok=True,parents=True)
                local(name).write_bytes(data)
            updated.extend(todo)
            print(video, 'changed' if todo else 'matched', len(todo))
    # Only successfully registered clips may be visible without JavaScript.
    if pages:
        galleries = gallery_updates(rows + new, now)
        if galleries:
            xml = local('sitemap.xml').read_text('utf8')
            updated_xml = dated_sitemap(xml, xml, galleries, now.date().isoformat())
            if updated_xml != xml:
                galleries['sitemap.xml'] = updated_xml.encode('utf8')
        for name, data in galleries.items():
            local(name).write_bytes(data)
            updated.append(name)
    if new or revised:
        local(INDEX).write_bytes(json.dumps(rows+new, indent=1).encode('utf8'))
        updated.append(INDEX)
    print(f'{len(new)} registrations, {len(updated)} changed files, {len(failed)} failures')
    return updated, failed


def targets(feature_only=False):
    feature, pages = homepages()
    poster = home.COVER.as_posix()
    expected = {}
    if feature is not None:
        data = local(poster).read_bytes()
        digest = sha256(data).hexdigest()[:16]
        if any(old != digest for _, old in pages.values()):
            raise ValueError('Stale local homepage version')
        expected = {poster: data, poster+'?v='+digest: data}
    for name in pages:
        expected[name[:-len('index.html')]] = local(name).read_bytes()
    if not feature_only:
        rows = load_rows()
        aliases = article_paths()
        owners = inventory(rows, aliases, feature)
        paths = {name for items in owners.values() for name in items}
        if (feature is not None and poster not in paths) or not set(aliases).issubset(paths):
            raise ValueError('Incomplete thumbnail registration')
        for name in paths:
            expected[name] = local(name).read_bytes()
        expected[INDEX] = local(INDEX).read_bytes()
        expected['sitemap.xml'] = local('sitemap.xml').read_bytes()
        for name in search_indexes():
            expected[name] = local(name).read_bytes()
        for name in video_pages():
            expected[name.removesuffix('index.html')] = local(name).read_bytes()
    return expected


def verify(feature_only=False):
    """Check the URLs users see, including bare paths that may still be cached."""
    expected = targets(feature_only)
    pending = list(expected)

    def matches(path):
        try:
            return get(SITE+path) == expected[path]
        except (OSError, ValueError):
            return False

    with ThreadPoolExecutor(max_workers=5) as pool:
        for delay in [0, 20, 40, 70, 120, 180, 210]:
            if delay:
                time.sleep(delay)
            pending = [k for k, good in zip(pending, pool.map(matches, pending)) if not good]
            print('Public checks:', len(expected)-len(pending), 'of', len(expected), 'matched', flush=True)
            if not pending:
                return True
    for path in pending:
        print('::error::Stale or unavailable: '+SITE+path)
    return False


def main():
    if sys.argv[1:] in (['--verify'], ['--verify-feature']):
        return 0 if verify(sys.argv[1] == '--verify-feature') else 1
    if sys.argv[1:] != ['--sync']:
        raise SystemExit('Use --sync, --verify or --verify-feature')
    updated, failed = sync()
    # The workflow stages only these exact, validated destinations.
    import os
    if os.environ.get('RUNNER_TEMP'):
        report = Path(os.environ['RUNNER_TEMP']) / 'thumbnail-paths'
        report.write_bytes(b''.join(path.encode('ascii')+b'\0' for path in sorted(updated)))
    feed_errors = {kind+' feed' for kind in TYPES}
    sync_health.observe({'long': 'long feed' not in failed, 'short': 'short feed' not in failed,
                         'covers': not (set(failed) - feed_errors)})
    return 3 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
