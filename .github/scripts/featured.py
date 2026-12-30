"""Publish homepage cards and their blog posts from one validated playlist."""
from datetime import datetime, timezone
from hashlib import sha256
from html import escape
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen
import json
import os
import approved_articles
import blog_sync
import film_article
import episode_seo as seo
import sync_health
import re
import time
import xml.etree.ElementTree as ET

CHANNEL = 'UCCTc6ta3UVeWoTQDXHB31Iw'
PLAYLIST = 'UULF' + CHANNEL[2:]  # YouTube's full video uploads
FEED = 'https://www.youtube.com/feeds/videos.xml?playlist_id=' + PLAYLIST
WATCH = 'https://www.youtube.com/watch?v='
EXCLUDED = {'J-2c-6FlxLw', 'dOh0qc24eOo', 'VwMjJgLD05A'}  # Channel trailers
YT = '{http://www.youtube.com/xml/schemas/2015}'
ATOM = '{http://www.w3.org/2005/Atom}'
MEDIA = '{http://search.yahoo.com/mrss/}'
COVER = Path('img/v/featured.webp')
PAGES = {
    'en': ('Play', 'Watch on YouTube', 'More videos', 'Read the full story'),
    'de': ('Abspielen', 'Auf YouTube ansehen', 'Weitere Videos', 'Zum Artikel'),
    'es': ('Reproducir', 'Ver en YouTube', 'Más vídeos', 'Leer la historia completa'),
    'fr': ('Lire', 'Voir sur YouTube', 'Plus de vidéos', 'Lire l’article'),
    'id': ('Putar', 'Tonton di YouTube', 'Video lainnya', 'Baca selengkapnya'),
    'ja': ('再生', 'YouTube で見る', 'ほかの動画', '記事を読む'),
    'pt': ('Reproduzir', 'Ver no YouTube', 'Mais vídeos', 'Ler a história completa'),
}
ID = re.compile(r'[A-Za-z0-9_-]{11}')
# Match either the English spotlight or a localized hero, including future generator rebuilds.
CARD = re.compile(r'<div class="yt" data-yt="[\w-]{11}"[^>]*>\s*<img [^>]+>\s*'
                  r'<button class="play"[^>]*>(?P<svg><svg\b.*?</svg>)</button>\s*</div>\s*'
                  r'(?P<label><div><p class="label">[^<]*</p>)?\s*'
                  r'<h2 class="feature-title">.*?</h2>\s*<p class="(?:summary|feature-meta)">.*?</p>\s*'
                  r'<div class="btn-row">.*?</div>', re.S)

# The site's new catalog opens on December 26, 2026, at 07:00 Toronto time.
# A new timestamp must never reintroduce a retired video or trailer.
OPENING = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)
RETIRED = frozenset((
    '042c4bd92e5fdeb9582ec8d98a36cb9cda27b3c5c53224396c263c3f14b3bb0f',
    '046de797cfafd7310702c368962835ea4787a2b6d5cbdc6256975b0f93520b17',
    '07b1c10bcef3981ff17e0fecca0d74619e817263ce5eedefbfaaeba378430676',
    '11119ad2bc85125b835d61f5e7df5ccc5e26bc215780c239f39e1f254fe946d0',
    '19e22658d0ec351f7df628af49740c8beb8b9f39079636895eb5ea3fd7f1b9fc',
    '1ab4e3c5dcd407728a1187adf7418d3308d2c67a67307dddad1530511de6c555',
    '2f233bacffe5c39aca163003e8766436570686bfa2b9ac8b3c3db14e82fec852',
    '3812601aa19cf7f59c4c0efdd31bd8b07b3243818d72367e6e0415eaba2b0301',
    '3d75e630830f68039534dade40daf45df94a154291268e94ea85bdc084468467',
    '3d7b1580f2fdbf3083e85bf0c2b95bf5cf8a3bc076894ed2c0060cd51b205846',
    '3e0337030752425cba249aa03ff0d6e42c94723758125675b7a3a52f3db977ac',
    '3e6869cb72f2eb1d47ed7a58c2ee20549bc7f0b07c40c7aabf97f98a72984de4',
    '42908c9a5f8d4fa4c79b2a3342fe6cf6a0add4ae6fd9abd17aecc8e53d5fa461',
    '4e2bcf1ee218e04788cd7a36422db695d34a413ca1a7e2cdece477abf5546503',
    '5664f286a77f3d7fc54a62aea5de015c1230fe78b8d2dbebb800c50d23fec78d',
    '57de26f735cf19b4c9d5cafaaf177c3dfb6c7df4e7dad754074d51ade42700fb',
    '5bb8ff5ae44c4209bf80777364850972ad898d7913536f81532b65fb5c6cd043',
    '6be7714211dd1dd4bea3ae52d4d11beece7304cac2d1ecb002a7594f2e4094cf',
    '710a98264c711544a058c7f07b5da2d41ce58fcecb7d42c440d1d651991a7cb5',
    '714d985bd029cbfa5a3ef51479f09d1ad51a8c101f030ea8191a9ec373f0bc52',
    '7811cf78e9f10272fa7f4e25e8495fb8aa6e39f3acd4165a6309297930b210a8',
    '8827d125325bdc358ffae03b2204848a52c291b722f84e75ece4c0c3404e3f7b',
    '8e7fbc1c9cfbcb75718787d2cb84dea16c0e84032d004599e6e07bf20e5f0e4b',
    '91badc57e52c515ef416c550d7c337f94ee558a494cc57832f2a5bc5b639bec0',
    '9ac917d0630aaaa2b5930615c65e2a8cbb2cb0a8a48f08e3eb7bd2d60cf9cb22',
    '9dba1e41fccec843810b3c5908d92478ed5b8c044ea2e3dae19c87e81f035f39',
    'a22e139e59c269ae79e93d244d8ba01abb99766571eb720094a8d1a5168eab88',
    'b3f10cf9eb62ef553cfec0792f9bdccaa4d70b917f7b133b5f03f8f8d8f3bcc9',
    'b7228a6819021cb9f11181e5ebbfe0b1ba16243cc62929f63d880ca5192e7c33',
    'baac6cf61fdb3c1faf469aa1dfbc70fb0980b11998c2678953485c9d2a40bfed',
    'bd0172a2c9ed94a00485433a137302f108b90bceaa10e0a284dca145a2fe68b9',
    'd8f2eb95bbaa8159355bf120a299856db7036429e151abf9ed768da9b0937f3e',
    'db761a1ae2779a6035180d00165a22d5c4f88043147e6031a6188e49a99fe576',
    'e7193c14c72dfa8cd924aad50eb18f849c11efc43f5c4edab601a10dbcda5501',
    'edc9721ab7ceae951f6471f5bb6abff8944c78c4211c58b07aec53062f40b593',
    'ee091a361f5c3f7c76ebe200e32c033051d9a90fc38e40aa6dd40060db055b82',
    'f445819990842ade09f8eebafcd09a4323429ee24770102887f1ef41f69f4688',
    'f522be12597e5c7c3661fb22253aa39fc58be557a1121f9619b5330ce9eb678c',
    'f92ad668f7a31cac84b493cdfc9f71a2c71c1506ae799be5bb6d211943873485',
))
WAITING = '<!-- opening:awaiting-first-episode -->'
END_WAITING = '<!-- opening:end -->'
# The small note beside the Step inside button. A page without it is left alone.
FRONT = re.compile(r'<!-- front:episode -->.*?<!-- front:end -->', re.S)
LATEST = {'en': 'Latest story', 'de': 'Neueste Geschichte', 'es': 'Última historia', 'fr': 'Dernière histoire',
          'id': 'Kisah terbaru', 'ja': '最新の実話', 'pt': 'História mais recente'}


def permitted(video, published):
    return (published.tzinfo is not None and published >= OPENING
            and sha256(video.encode('ascii')).hexdigest() not in RETIRED)


class NothingPublic(ValueError):
    pass


def playlist_if_started(url, *, empty):
    # Until the first long video or Short, YouTube can return 404 for just
    # that playlist. Verify the channel before accepting an empty state.
    from urllib.error import HTTPError
    try:
        return sync_health.playlist(url)
    except HTTPError as error:
        allowed = {'https://www.youtube.com/feeds/videos.xml?playlist_id='+p+CHANNEL[2:]
                   for p in ('UULF', 'UUSH')}
        if not (empty and error.code == 404 and error.url == url and url in allowed):
            raise
        raw = sync_health.playlist('https://www.youtube.com/feeds/videos.xml?channel_id='+CHANNEL)
        if raw is None:
            return None
        require(b'<!DOCTYPE' not in raw.upper() and b'<!ENTITY' not in raw.upper(), 'Unexpected channel feed')
        feed = ET.fromstring(raw)
        link = feed.find(ATOM+'link[@rel="alternate"]')
        require(feed.tag == ATOM+'feed' and feed.findtext(YT+'channelId') in (CHANNEL, CHANNEL[2:])
                and link is not None and link.get('href') == 'https://www.youtube.com/channel/'+CHANNEL,
                'Unexpected channel')
        # A public channel response is never a substitute for validated episode data.
        print('Waiting for the first public entry in',url.split('=')[-1][:4])
        return b''


def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def get(url, cap):
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers={'User-Agent': 'Mozilla/5.0 (compatible; TheQuietWorks/1.0; +https://thequietworkshq.com/)'}), timeout=15) as f:
                require(f.status == 200 and f.url == url, 'Unexpected response')
                raw = f.read(cap + 1)
                require(0 < len(raw) <= cap, 'Unexpected response size')
                return raw
        except (ValueError, OSError):
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))

# Use a channel label or disclosure, never just the word "trailer", runtime
# or a general AI credit. Check the entire description before shortening it.
LABEL = re.compile(
    r'(?:^|[|:·•–—\[(]|\s-\s)\s*(?:official\s+)?channel\s+trailer'
    r'(?:\s+(?:\d{4}|v\d+))?\s*(?:$|[|:·•–—\])!.]|-\s)', re.I)
DISCLOSURE = re.compile(
    r'(?:^|[.!?]\s+)this\s+(?:channel\s+)?trailer\s+uses\s+'
    r'ai(?:[\s‐‑–-]+generated)?\s+narration\b', re.I)
HASHTAG = re.compile(r'(?<!\S)#channeltrailer\b', re.I)

def is_channel_trailer(title, description):
    for line in [title, *description.splitlines()]:
        if LABEL.search(line) or HASHTAG.search(line) or DISCLOSURE.search(line.strip()):
            return True
    return False

def episodes(raw, now, shorts, *, previous=None):
    require(b'<!DOCTYPE' not in raw.upper() and b'<!ENTITY' not in raw.upper(), 'Unexpected feed declaration')
    feed = ET.fromstring(raw)
    require(feed.tag == ATOM+'feed' and feed.findtext(YT+'channelId') == CHANNEL
            and feed.findtext(YT+'playlistId') == PLAYLIST, 'Unexpected channel or playlist')
    rows = []
    trailers = set(EXCLUDED)
    for e in feed.findall(ATOM+'entry'):
        vid = e.findtext(YT+'videoId', '')
        link = e.find(ATOM+'link[@rel="alternate"]')
        require(e.findtext(YT+'channelId') == CHANNEL and ID.fullmatch(vid), 'Unexpected video identity')
        if vid in shorts or vid in EXCLUDED:
            continue
        require(link is not None, 'Missing public link')
        if '/shorts/' in link.get('href',''):
            continue
        require(link.get('href') == WATCH+vid, 'Unexpected video link')
        published = datetime.fromisoformat(e.findtext(ATOM+'published','').replace('Z','+00:00'))
        title = ' '.join(e.findtext(ATOM+'title','').split())
        require(title and len(title) <= 250, 'Missing title')
        if not permitted(vid, published) or published > now or re.search(r'(?i)(?:^|\s)#shorts?\b',title):
            continue
        desc = e.findtext(MEDIA+'group/'+MEDIA+'description','').strip()
        if is_channel_trailer(title, desc):
            trailers.add(vid)
            continue
        intro = seo.snippet(title, desc)
        rows.append((published, vid, title, intro, desc))
    if not rows:
        raise NothingPublic('No eligible full episode. Keeping the current feature.')
    require(len({r[1] for r in rows}) == len(rows), 'Duplicate playlist entry')
    rows.sort(key=lambda r:r[0], reverse=True)
    item = rows[0]
    if previous:
        old_id, old_date = previous
        # A trailer can be newer than the episode it displaced. Only allow
        # that specific rollback when the old feature is a confirmed trailer.
        require(item[0] >= old_date or old_id in trailers,
                'Feed is older than the last known full episode')
    return rows

def select(raw, now, shorts, *, previous=None):
    return episodes(raw, now, shorts, previous=previous)[0][:4]

def cover_bytes(vid):
    from PIL import Image, ImageStat
    for variant in ['maxresdefault','hq720','mqdefault']:
        try:
            raw = get('https://i.ytimg.com/vi/'+vid+'/'+variant+'.jpg', 6_000_000)
            with Image.open(BytesIO(raw), formats=('JPEG',)) as im:
                require(320 <= im.width <= 4096 and abs(im.width / im.height - 16/9) < .01,
                        'Invalid widescreen cover')
                img = im.convert('RGB')
                require(max(ImageStat.Stat(img.resize((48,27))).stddev)>5,'Placeholder cover')
                img.info.clear()
                output=BytesIO()
                img.save(output,'WEBP',quality=89,method=5)
                return output.getvalue()
        except (OSError, ValueError):
            if variant == 'mqdefault':
                raise

def story(lang, video):
    folder = Path('blog') if lang == 'en' else Path(lang)/'blog'
    for article in sorted(folder.glob('*/index.html')):
        slug = article.parent.name
        if re.fullmatch('[a-z0-9-]+',slug) and not article.is_symlink() and ('youtube.com/embed/'+video) in article.read_text('utf8'):
            return slug
    return ''

def poster_sizes(cover, root):
    """Use only the local variants owned by the matching catalog row."""
    if not cover or not re.fullmatch(r'img/v/[\w-]+-640\.webp', cover):
        return ''
    variants = [(cover[:-8]+str(w)+'.webp', w) for w in (640,960,1280)]
    if not all(blog_sync.local(name).is_file() for name, _ in variants):
        return ''
    sources = ', '.join(f'{root}{name} {w}w' for name,w in variants)
    return f' srcset="{sources}" sizes="(max-width: 810px) calc(100vw - 48px), (max-width: 1200px) 46vw, 590px"'

def render(page, lang, item, digest, *, slug=None, translated=False, cover='', read_label=''):
    date, video, title, intro = item
    play, watch, more, read = PAGES[lang]
    if WAITING in page:
        require(page.count(WAITING) == page.count(END_WAITING) == 1 and not CARD.search(page),
                'Invalid opening panel')
        first, remainder = page.split(WAITING)
        _, last = remainder.split(END_WAITING)
        template = Path(__file__).resolve().parent.parent / 'templates' / (lang+'-spotlight.html')
        page = first + template.read_text('utf8').rstrip() + last
    require(page.count('class="feature-title"') == 1, 'Unexpected feature count')
    matches=list(CARD.finditer(page))
    require(len(matches)==1 and bool(matches[0]['label'])==(lang=='en'), 'Homepage layout changed: '+lang)
    m=matches[0]
    if slug is None:
        slug=story(lang,video)
    dest='blog/'+slug+'/' if slug else 'videos/'
    root='' if lang=='en' else '../'
    local='' if lang=='en' else '../'+lang+'/'
    title=escape(title)
    url=WATCH+video
    published=date.astimezone(timezone.utc).isoformat()
    attrs=f' data-story="{slug}"' if slug else ''
    picture=(f'<div class="yt" data-yt="{video}" data-published="{published}"{attrs}>\n'
             f'        <img src="{root}img/v/featured.webp?v={digest}"{poster_sizes(cover,root)} width="640" height="360" alt="{title}" loading="lazy" decoding="async" fetchpriority="low">\n'
             f'        <button class="play" type="button" aria-label="{play}: {title}">{m["svg"]}</button>\n'
             '      </div>\n      ')
    stamp=f'<time datetime="{published}">{date.date().isoformat()}</time>'
    info='<p class="summary">'+(escape(intro) if intro else stamp)+'</p>' if lang=='en' or translated else '<p class="feature-meta">YouTube · '+stamp+'</p>'
    heading = f'<a href="{local}{dest}">{title}</a>' if slug else title
    if slug and read_label:
        read = escape(read_label)
    card=(picture+(m['label'] or '')+f'<h2 class="feature-title">{heading}</h2>\n'
          f'      {info}\n      <div class="btn-row">\n'
          f'        <a class="btn btn-cream" href="{url}" rel="noopener" target="_blank">{watch}</a>\n'
          f'        <a class="btn btn-ghost" href="{local}{dest}">{read if slug else more}</a>      </div>')
    page = page[:m.start()]+card+page[m.end():]
    require(len(FRONT.findall(page)) <= 1, 'Repeated front note: '+lang)
    text_lang = lang if translated else 'en'
    note = (f'<!-- front:episode --><a class="front-latest" href="{local}{dest}"><i aria-hidden="true"></i>'
            f'<span><b>{LATEST[lang]}</b><strong lang="{text_lang}">{title}</strong></span></a><!-- front:end -->')
    return FRONT.sub(lambda _: note, page)

class PosterUnavailable(Exception):
    pass


def acquire_poster(video):
    try:
        return cover_bytes(video)
    except OSError as exc:
        url = 'https://i.ytimg.com/vi/' + video + '/mqdefault.jpg'
        if not sync_health.temporary(exc, url):
            raise
        raise PosterUnavailable from exc


def refresh(raw, now, acquire=acquire_poster, *, sync_blog=False, require_articles=True, approved=None):
    catalog=json.loads(Path('thumbs.json').read_bytes())
    short_ids={r['id'] for r in catalog if r['kind']=='short'}
    paths={lang:Path('index.html') if lang=='en' else Path(lang)/'index.html' for lang in PAGES}
    pages={k:p.read_bytes().decode('utf8') for k,p in paths.items()}
    for p in [*paths.values(),COVER]:
        require(p.resolve()==Path.cwd()/p, 'Indirect output path')
    existing=CARD.search(pages['en'])
    if existing:
        require(not any(WAITING in page for page in pages.values()), 'Mixed homepage states')
        current_id = re.search(r'data-yt="([\w-]{11})"', existing[0])[1]
        stamp = re.search(r'data-published="([^"]+)"', existing[0])
        previous = (current_id, datetime.fromisoformat(stamp[1])) if stamp else None
    else:
        require(all(p.count(WAITING)==p.count(END_WAITING)==1 and not CARD.search(p)
                    for p in pages.values()), 'Missing English spotlight')
        current_id, previous = None, None
    try:
        rows = episodes(raw, now, short_ids, previous=previous)
    except NothingPublic:
        print('No new eligible public episode. Kept the existing website.')
        return []
    docs = blog_sync.companions(rows) if sync_blog else {}
    released = {}
    if sync_blog and require_articles:
        # Follow only verified public rows. Never let the private package add
        # IDs to the feed or replace a published correction or translation.
        if approved:
            for row in rows:
                vid = row[1]
                if vid in docs:
                    continue
                candidate = approved_articles.for_public_film(approved, row, now)
                if candidate is None:
                    continue
                dest = blog_sync.local('.github/episode-details/'+vid+'.json')
                require(not dest.exists(), 'Existing editorial record needs review')
                doc = json.loads(candidate)
                film_article.validate(doc, row, seo.chapter_list(row[4], blog_sync.CHAPTER))
                docs[vid] = doc
                released[dest] = candidate
        pending=[r[1] for r in rows if r[1] not in docs]
        if pending:
            print('::warning::Missing full film articles and chapter sources: '+', '.join(pending))
        require(rows[0][1] in docs, 'Prepare the companion for '+rows[0][1]+
                ' before updating the blog. No website files written.')
        # Older missing editions must not replace newer, complete work or
        # fall back to republishing a YouTube description as an article.
        rows=[r for r in rows if r[1] in docs]
        # Only public, validated records reach here. English is a valid fallback,
        # but translated navigation alone does not make a translated story.
        english_only = [r[1] for r in rows if set(docs[r[1]]['editions']) == {'en'}]
        if english_only:
            print('::warning::Story text is still English in the other language menus. '
                  'Add the missing article editions for: ' + ', '.join(english_only))
    item = rows[0][:4]
    video = item[1]
    same = current_id == video
    # Keep the verified image between checks. A generator rebuild can replace the card.
    data=COVER.read_bytes() if COVER.exists() and same and previous else b''
    if not data or ('featured.webp?v='+sha256(data).hexdigest()[:16]) not in existing[0]:
        data=acquire(video)
    require(data[:4]==b'RIFF' and data[8:12]==b'WEBP','Invalid cover bytes')
    digest=sha256(data).hexdigest()[:16]
    updates, slugs, articles = (blog_sync.prepare(rows, PAGES, catalog, companions_by_id=docs)
                                if sync_blog else ({}, {}, {}))
    for lang, page in pages.items():
        slug = slugs[lang] if sync_blog else None
        display, translated, cover, read_label = item, False, '', ''
        if sync_blog:
            index = paths[lang].parent/'search-index.json'
            match = next((p for p in json.loads(updates.get(index,b'[]')) if p.get('video') == video), None)
            if match:
                cover, read_label = match.get('i',''), match.get('c','')
                if match.get('sources') and match.get('lang')==lang:
                    read_label=film_article.UI[lang][0]
            if match and match.get('lang') == lang:
                display = (*item[:2], match['t'], match['d'])
                translated = lang != 'en'
        rendered = render(page, lang, display, digest, slug=slug, translated=translated,
                          cover=cover, read_label=read_label)
        if sync_blog:
            rendered = seo.home_archive(rendered, lang, video, articles[lang])
        updates[paths[lang]] = rendered.encode('utf8')
    updates[COVER]=data
    if sync_blog:
        blog_sync.validate(updates, paths, slugs, video)
        # Stage the matching source record in the same commit as the completed
        # article and only after every page and the homepage have been built.
        updates.update(released)
        sitemap = blog_sync.local('sitemap.xml')
        changed_pages = [file.as_posix() for file, value in updates.items()
                         if file.name == 'index.html' and (not file.is_file() or file.read_bytes() != value)]
        updates[sitemap] = blog_sync.seo.dated_sitemap(
            sitemap.read_text('utf8'), updates[sitemap].decode('utf8'),
            changed_pages, now.date().isoformat()).encode('utf8')
    changed=[]
    for dest, contents in updates.items():
        if not dest.is_file() or dest.read_bytes()!=contents:
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(contents)
            changed.append(dest.as_posix())
    print('Full episode',video,'·',len(changed),'file(s) changed.')
    return changed

def main():
    approved = approved_articles.unpack(os.environ.pop('TQW_APPROVED_FILM_ARTICLES_V1', ''))
    if approved:
        print('Private article package loaded. Only matching public full films are eligible.')
    waiting = WAITING in Path('index.html').read_text('utf8')
    raw = playlist_if_started(FEED, empty=waiting)
    if raw == b'':
        from thumbnail_sync import targets
        targets(feature_only=True)
        sync_health.observe({'long': True})
        return 0
    if raw is None:
        results = {'long': False}
    else:
        try:
            changed = refresh(raw, datetime.now(timezone.utc), sync_blog=True, approved=approved)
            if os.getenv('RUNNER_TEMP'):
                report = Path(os.environ['RUNNER_TEMP']) / 'episode-paths'
                report.write_bytes(b''.join(name.encode('ascii')+b'\0' for name in changed))
        except PosterUnavailable:
            results = {'long': True, 'poster': False}
        else:
            sync_health.observe({'long': True, 'poster': True})
            return 0
    # A deferral is only safe if all seven homepages have the same feature
    # and each references the actual digest of the saved poster.
    from thumbnail_sync import targets
    targets(feature_only=True)
    sync_health.observe(results)
    print('::warning::YouTube unavailable. Kept the verified feature. No publish attempted.')
    return 3


if __name__ == '__main__':
    raise SystemExit(main())
