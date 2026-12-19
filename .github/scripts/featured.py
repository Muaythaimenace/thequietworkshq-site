"""Publish homepage cards and their blog posts from one validated playlist."""
from datetime import datetime, timezone
from hashlib import sha256
from html import escape
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen
import json
import os
import blog_sync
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
        if published > now or re.search(r'(?i)(?:^|\s)#shorts?\b',title):
            continue
        desc = e.findtext(MEDIA+'group/'+MEDIA+'description','').strip()
        if is_channel_trailer(title, desc):
            trailers.add(vid)
            continue
        intro = desc.splitlines()[0].strip() if desc else ''
        if len(intro) > 220 or len(intro) < 20 or re.search(r'https?:|www\.|#|\d+:\d+',intro,re.I):
            intro = ''
        rows.append((published, vid, title, intro, desc))
    require(rows, 'No eligible full episode. Keeping the current feature.')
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

def render(page, lang, item, digest, *, slug=None):
    date, video, title, intro = item
    play, watch, more, read = PAGES[lang]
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
             f'        <img src="{root}img/v/featured.webp?v={digest}" width="640" height="360" alt="{title}" fetchpriority="high">\n'
             f'        <button class="play" type="button" aria-label="{play}: {title}">{m["svg"]}</button>\n'
             '      </div>\n      ')
    stamp=f'<time datetime="{published}">{date.date().isoformat()}</time>'
    info='<p class="summary">'+(escape(intro) if intro else stamp)+'</p>' if lang=='en' else '<p class="feature-meta">YouTube · '+stamp+'</p>'
    heading = f'<a href="{local}{dest}">{title}</a>' if slug else title
    card=(picture+(m['label'] or '')+f'<h2 class="feature-title">{heading}</h2>\n'
          f'      {info}\n      <div class="btn-row">\n'
          f'        <a class="btn btn-cream" href="{url}" rel="noopener" target="_blank">{watch}</a>\n'
          f'        <a class="btn btn-ghost" href="{local}{dest}">{read if slug else more}</a>      </div>')
    return page[:m.start()]+card+page[m.end():]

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


def refresh(raw, now, acquire=acquire_poster, *, sync_blog=False):
    catalog=json.loads(Path('thumbs.json').read_bytes())
    short_ids={r['id'] for r in catalog if r['kind']=='short'}
    paths={lang:Path('index.html') if lang=='en' else Path(lang)/'index.html' for lang in PAGES}
    pages={k:p.read_bytes().decode('utf8') for k,p in paths.items()}
    for p in [*paths.values(),COVER]:
        require(p.resolve()==Path.cwd()/p, 'Indirect output path')
    existing=CARD.search(pages['en'])
    require(existing,'Missing English spotlight')
    current_id = re.search(r'data-yt="([\w-]{11})"', existing[0])[1]
    stamp = re.search(r'data-published="([^"]+)"', existing[0])
    previous = (current_id, datetime.fromisoformat(stamp[1])) if stamp else None
    rows = episodes(raw, now, short_ids, previous=previous)
    item = rows[0][:4]
    video = item[1]
    same = current_id == video
    # Keep the verified image between checks. A generator rebuild can replace the card.
    data=COVER.read_bytes() if COVER.exists() and same and previous else b''
    if not data or ('featured.webp?v='+sha256(data).hexdigest()[:16]) not in existing[0]:
        data=acquire(video)
    require(data[:4]==b'RIFF' and data[8:12]==b'WEBP','Invalid cover bytes')
    digest=sha256(data).hexdigest()[:16]
    updates, slugs = blog_sync.prepare(rows, PAGES, catalog) if sync_blog else ({}, {})
    for lang, page in pages.items():
        slug = slugs[lang] if sync_blog else None
        updates[paths[lang]]=render(page,lang,item,digest,slug=slug).encode('utf8')
    updates[COVER]=data
    if sync_blog:
        blog_sync.validate(updates, paths, slugs, video)
    changed=[]
    for dest, contents in updates.items():
        if not dest.is_file() or dest.read_bytes()!=contents:
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(contents)
            changed.append(dest.as_posix())
    print('Full episode',video,'·',len(changed),'file(s) changed.')
    return changed

def main():
    raw = sync_health.playlist(FEED)
    if raw is None:
        results = {'long': False}
    else:
        try:
            changed = refresh(raw, datetime.now(timezone.utc), sync_blog=True)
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
