"""Build episode notes and their discovery links in the same commit as the feature.

The website is a static export. Reuse its localized article shell, never its
editorial body or metadata. Only pages bearing our intact signature can refresh.
"""
from datetime import datetime, timezone
from email.utils import format_datetime, parsedate_to_datetime
from hashlib import sha256
from html import escape, unescape
import json
from pathlib import Path
import re
import unicodedata
from xml.etree import ElementTree as ET

SITE = 'https://thequietworkshq.com/'
SHELL = 'episode-entry-template'
EMBED = 'https://www.youtube.com/embed/'
WATCH = 'https://www.youtube.com/watch?v='
LABELS = {
    'en': ('Episode notes', 'Blog', 'Jump to a moment'),
    'de': ('Folgenotizen auf Englisch', 'Blog', 'Zu einem Kapitel springen'),
    'es': ('Notas del episodio en inglés', 'Blog', 'Ir a un capítulo'),
    'fr': ('Notes de l’épisode en anglais', 'Blog', 'Aller à un chapitre'),
    'id': ('Catatan episode dalam bahasa Inggris', 'Blog', 'Pilih bab'),
    'ja': ('エピソードノート（英語）', 'ブログ', 'チャプターを選ぶ'),
    'pt': ('Notas do episódio em inglês', 'Blog', 'Ir para um capítulo'),
}
VIDEO = re.compile(r'<meta property="og:video" content="https://www\.youtube\.com/embed/([\w-]{11})">')
SIGN = re.compile(r'<!-- episode-notes ([a-f0-9]{64}) -->\n\Z')
LD = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)
CHAPTER = re.compile(r'((?:\d{1,2}:)?\d{1,2}:[0-5]\d)\s+(.+)')
LINK = re.compile(r'https://(?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}(?:/[^\s<>"\\]*)?')


def check(condition, message):
    if not condition:
        raise ValueError(message)


def local(name):
    p = Path(name)
    check(not p.is_absolute() and '..' not in p.parts and p.resolve() == Path.cwd()/p,
          'Indirect blog path: '+str(p))
    if p.exists():
        check(p.is_file() and p.stat().st_nlink == 1, 'Unexpected file: '+str(p))
    return p


def replace_once(text, pattern, replacement):
    result, count = re.subn(pattern, lambda _: replacement, text, flags=re.S)
    check(count == 1, 'Website template changed: '+pattern)
    return result


def ld(value):
    data = json.dumps(value, ensure_ascii=False).replace('<', r'\u003c')
    return '<script type="application/ld+json">'+data+'</script>'


def slug_for(title, video):
    plain = unicodedata.normalize('NFKD', title.lower()).encode('ascii', 'ignore').decode()
    stem = re.sub('[^a-z0-9]+', '-', plain.replace("'", '')).strip('-')[:72].rstrip('-')
    # Stable collision protection even for two identical titles.
    return (stem or 'episode')+'-'+sha256(video.encode('ascii')).hexdigest()[:8]


def poster(row):
    if row and row['kind'] == 'long':
        name = row['img']
        check(re.fullmatch(r'img/v/[\w-]+-1280\.jpg', name), 'Invalid cover path')
        small = name[:-8]+'640.webp'
        if local(name).is_file() and local(small).is_file():
            return name, small
    # The separate thumbnail job can run later than the full-episode job.
    check(local('img/og-default.jpg').is_file(), 'Missing default cover')
    return 'img/og-default.jpg', ''


def notes(description, chapter_label):
    """Preserve source wording, credits and disclosures. No raw HTML from feeds."""
    sections, chapters = [], []
    for block in re.split(r'\n\s*\n', description.strip()):
        lines = []
        for line in block.splitlines():
            line = line.strip()
            match = CHAPTER.fullmatch(line)
            if match:
                stamp, title = match.groups()
                seconds = 0
                for part in stamp.split(':'):
                    seconds = seconds * 60 + int(part)
                chapters.append(f'<li><a href="?t={seconds}#watch" data-seek="{seconds}">'
                                f'<span class="t">{stamp}</span> {escape(title)}</a></li>')
            elif line and line.lower() != 'chapters' and not re.fullmatch(r'(?:#\w+\s*)+', line):
                if LINK.fullmatch(line):
                    label = lines.pop() if lines and not lines[-1].startswith('<a ') else line.split('/')[2]
                    lines.append(f'<a href="{escape(line)}" rel="noopener noreferrer">{label}</a>')
                else:
                    lines.append(escape(line))
        if lines:
            sections.append('<p>'+'<br>'.join(lines)+'</p>')
    jump = (f'<details class="chapters" open><summary>{chapter_label}</summary>'
            '<ol>'+''.join(chapters)+'</ol></details>') if chapters else ''
    return jump, '\n'.join(sections)



STORY_LABEL = {
    'en': 'Full story', 'de': 'Artikel auf Englisch', 'es': 'Artículo en inglés',
    'fr': 'Article en anglais', 'id': 'Artikel dalam bahasa Inggris',
    'ja': '記事（英語）', 'pt': 'Artigo em inglês',
}
FILTER = {
    'en': 'Video stories', 'de': 'Videogeschichten', 'es': 'Historias en vídeo',
    'fr': 'Histoires en vidéo', 'id': 'Cerita video', 'ja': '動画のストーリー', 'pt': 'Histórias em vídeo',
}
READING_STYLE = """<style>
.post-body{min-width:0;overflow-wrap:anywhere}.post-grid .toc{max-height:calc(100vh - 116px);overflow:auto}
.post .jump-small{display:none}.post .jump-small a{display:block;padding:6px 0}
.post .reader-note{padding:14px 18px;border-left:4px solid var(--amber);background:var(--cream);
color:var(--navy);border-radius:6px;line-height:1.55;font-size:1rem}
.post .reader-note a{color:inherit}.post .reader-credit{margin-top:2rem}
.post .ref{font-size:.8em;font-weight:700;white-space:nowrap}
.post :is(h2,section,li,details,div)[id]{scroll-margin-top:105px}
.post .sources li:target{background:var(--cream)}
@media(max-width:1060px){.post .jump-small{display:block;margin-bottom:22px}
.post .jump-small summary{cursor:pointer;font-weight:700;padding:12px 0;color:var(--navy)}}
</style>"""


def editorial(video):
    """Only local, reviewed text bound to this exact video can replace feed notes."""
    check(re.fullmatch(r'[A-Za-z0-9_-]{11}', video), 'Invalid story ID')
    path = local('.github/articles/'+video+'.json')
    if not path.exists():
        return None
    doc = json.loads(path.read_bytes())
    check(doc['id'] == video and doc['answer'] and doc['facts'] and doc['sections']
          and doc['faq'] and doc['sources'] and doc['credit'], 'Incomplete article '+video)
    ids = {'watch', 'in-short', 'story', 'sources', 'faq', 'chapters', 'main'}
    for section in doc['sections']:
        slug = section[0]
        check(len(section) >= 3 and re.fullmatch('[a-z][a-z0-9-]*', slug) and slug not in ids,
              'Duplicate or invalid section '+slug)
        ids.add(slug)
    for label, url in doc['sources']:
        check(label and LINK.fullmatch(url), 'Invalid source in '+video)
    return doc


def reader(doc, prose, with_chapters):
    links = [('watch', 'Watch the video')]
    if with_chapters:
        links.append(('chapters', 'Video chapters'))
    alert = ''
    if doc:
        def cited(value):
            def ref(m):
                n = int(m[1])
                check(1 <= n <= len(doc['sources']), 'Unknown citation '+str(n))
                return f'<a class="ref" href="#source-{n}" aria-label="Source {n}">[{n}]</a>'
            return re.sub(r'\[(\d+)\]', ref, escape(value))

        if doc.get('alert'):
            alert = '<p class="reader-note" lang="en">'+cited(doc['alert'])+'</p>'
        links.append(('in-short', 'In short'))
        items = ''.join('<li>'+cited(v)+'</li>' for v in doc['facts'])
        parts = [f'<section class="facts" id="in-short"><h2>In short</h2><ul>{items}</ul></section>',
                 '<div class="prose">']
        for slug, heading, *paragraphs in doc['sections']:
            links.append((slug, heading))
            parts.append(f'<h2 id="{slug}">{escape(heading)}</h2>')
            parts.extend('<p>'+cited(p)+'</p>' for p in paragraphs)
        links.extend([('faq','Questions people ask'), ('sources','Sources')])
        parts.append('</div><section class="faq" id="faq"><h2>Questions people ask</h2>')
        for q, answer in doc['faq']:
            parts.append(f'<details><summary>{escape(q)}</summary><p>{cited(answer)}</p></details>')
        parts.append('</section><section class="sources" id="sources"><h2>Sources</h2><ol>')
        for n, (label, url) in enumerate(doc['sources'], 1):
            parts.append(f'<li id="source-{n}"><a href="{escape(url)}" rel="noopener noreferrer" '
                         f'data-source="{escape(url.split("/")[2])}">{escape(label)}</a></li>')
        parts.append('</ol></section><p class="small reader-credit">'+escape(doc['credit'])+'</p>')
        content = '\n'.join(parts)
    else:
        links.append(('episode-notes', 'Episode notes'))
        content = '<div class="prose"><h2 id="episode-notes">Episode notes</h2>'+prose+'</div>'
    nav = '<ol>'+''.join(f'<li><a href="#{slug}">{escape(name)}</a></li>' for slug,name in links)+'</ol>'
    grid = f"""<div class="wrap post-grid" lang="en">
    <aside class="toc" aria-label="On this page"><p class="toc-h">On this page</p>{nav}</aside>
    <div class="post-body" id="story">
      <details class="jump-small"><summary>On this page</summary>{nav}</details>
      {content}
    </div>
  </div>"""
    return alert, grid


def article(shell, lang, row, slug, image, watch):
    date, video, title, intro, description = row
    label, blog, chapter_label = LABELS[lang]
    prefix = '' if lang == 'en' else lang+'/'
    url = SITE+prefix+'blog/'+slug+'/'
    stamp = date.astimezone(timezone.utc).isoformat()
    day = stamp[:10]
    doc = editorial(video)
    if doc:
        label = STORY_LABEL[lang]
    summary = doc['answer'] if doc else intro or title
    heading, short = escape(title), escape(summary)
    page = shell.replace(SHELL, slug)
    # Remove ALL of the original article, including structured data and tags.
    top, body = page.split('<main id="main">')
    _, tail = body.split('</main>')
    tail = LD.sub('', tail)
    top = replace_once(top, r'<title>.*?(?=<link rel="canonical")',
                       f'<title>{heading}</title>\n<meta name="description" content="{short}">')
    meta = f"""<meta property="og:url" content="{url}">
<meta property="og:title" content="{heading}">
<meta property="og:description" content="{short}">
<meta property="og:type" content="article">
<meta property="og:image" content="{SITE}{image}">
<meta property="og:video" content="{EMBED}{video}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{heading}">
<meta name="twitter:description" content="{short}">
<meta name="twitter:image" content="{SITE}{image}">
<meta property="article:published_time" content="{stamp}">
<meta property="article:section" content="{label}">"""
    top = replace_once(top, r'<meta property="og:url".*?(?=<meta name="msvalidate\.01")', meta)
    # Keep the site's chapter cue handler for direct ?t= links.
    cue = re.search(r'<script>/\* \?t=SECONDS.*?</script>', body, re.S)
    check(cue and f'rel="canonical" href="{url}"' in top, 'Article shell changed')
    jump, prose = notes(description, chapter_label)
    alert, reading = reader(doc, prose, bool(jump))
    jump = jump.replace('<details class="chapters"', '<details class="chapters" id="chapters"')
    intro_html = f'<p lang="en" class="lead answer">{short}</p>' if doc else ''
    routes = ('<p class="routes" lang="en"><a href="#watch">Watch the video</a> · '
              '<a href="#story">Read the story</a> · <a href="#sources">Check the sources</a></p>') if doc else ''
    info = {'@context': 'https://schema.org', '@type': 'BlogPosting', 'headline': title,
            'description': summary, 'datePublished': stamp, 'url': url, 'inLanguage': 'en',
            'image': SITE+image, 'author': {'@type': 'Organization', 'name': 'The Quiet Works'},
            'subjectOf': {'@type': 'VideoObject', 'name': title, 'uploadDate': stamp,
                          'thumbnailUrl': SITE+image, 'embedUrl': EMBED+video}}
    if doc:
        info['dateModified'] = doc['updated']
        info['articleSection'] = label
        info['articleBody'] = '\n\n'.join(p for s in doc['sections'] for p in s[2:])
    top = top.replace('</head>', READING_STYLE+'</head>')
    content = f"""<main id="main">
<article class="post">
  <header class="post-head"><div class="wrap narrow">
    <p class="crumbs"><a href="../">{blog}</a> · {label}</p>
    <h1 lang="en">{heading}</h1>
    {intro_html}{alert}{routes}
    <p class="meta">The Quiet Works · <time datetime="{stamp}">{day}</time></p>
  </div></header>
  <div class="wrap narrow video-wrap" id="watch">
    <div class="player">
      <iframe src="{EMBED}{video}?rel=0&amp;enablejsapi=1&amp;hl={lang}" title="{heading}"
        allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
        referrerpolicy="strict-origin-when-cross-origin" allowfullscreen data-player></iframe>
      {cue[0]}
    </div>
    <div class="under-video"><a class="btn btn-line" href="{WATCH}{video}" rel="noopener" target="_blank">{watch}</a></div>
    {jump}
  </div>
  {reading}
  <div class="wrap narrow"><p class="under-video"><a class="btn btn-line" href="../">← {blog}</a></p></div>
</article>
{ld(info)}
</main>"""
    html = (top+content+tail).rstrip()+'\n'
    return html+'<!-- episode-notes '+sha256(html.encode()).hexdigest()+' -->\n'


def listing(lang, base, posts, index):
    label = FILTER[lang]
    start = '<div class="grid" data-list>'
    base = re.sub(r'<!-- opening:blog -->.*?<!-- opening:end -->','',base,flags=re.S)
    base = base.replace('data-browse hidden data-await', 'data-browse')
    before, grid = base.split(start)
    grid, after = grid.split('  </div>\n  <p class="empty"')
    # Curated cells are preserved byte-for-byte. Only replace the notes group.
    grid = re.sub(r'<!-- notes:start -->.*?<!-- notes:end -->', '', grid, flags=re.S)
    count = grid.count('class="cell"') + len(posts)
    before = re.sub(r'(<p class="count" data-count[^>]*>)\d+', lambda m:m[1]+str(count), before)
    before = re.sub(r'<li><button [^>]*data-cat="episode-notes".*?</li>', '', before)
    chip = (f'<li><button class="chip" type="button" data-cat="episode-notes" aria-pressed="false">'
            f'{label} <span class="n">{len(posts)}</span></button></li>')
    before = re.sub(r'(<ul class="chips" data-cat-chips.*?)(</ul>)',
                    lambda m:m[1]+chip+m[2], before, flags=re.S)
    root = '../' if lang == 'en' else '../../'
    cards, summaries = [], []
    for p in posts:
        title, slug, date = escape(p['t']), p['id'], p['date']
        search = unicodedata.normalize('NFKD', ' '.join([p['t'],p['k'],label]).lower())
        search = ''.join(c for c in search if not unicodedata.combining(c))
        thumb = root+(p['i'] or 'img/og-default.jpg')
        cards.append(f"""<div class="cell" data-date="{date}" data-min="{p['m']}" data-text="{escape(search)}">
<article class="card" data-cat="episode-notes" data-sub="">
  <a class="card-link" href="{root}{p['u']}" data-dest="{slug}">
    <div class="thumb"><img src="{thumb}" width="640" height="360" alt="" loading="lazy"></div>
    <div class="card-body"><p class="eyebrow">{escape(p['c'])}</p><h3 lang="en">{title}</h3>
    <p class="meta"><time datetime="{date}">{p['dt']}</time> · <span lang="en">{p['m']} min read</span> · Video</p></div>
  </a>
</article></div>""")
        summaries.append({'@type':'BlogPosting', 'headline':p['t'], 'url':SITE+p['u'],
                          'datePublished':date, 'inLanguage':'en'})
    html = before+start+'<!-- notes:start -->'+''.join(cards)+'<!-- notes:end -->'+grid
    html += '  </div>\n  <p class="empty"'+after
    urls = {p['url'] for p in summaries}
    def update_ld(match):
        data = json.loads(match[1])
        if data.get('@type') != 'Blog':
            return match[0]
        data['blogPost'] = summaries+[s for s in data['blogPost'] if s['url'] not in urls]
        return ld(data)
    html = LD.sub(update_ld, html)
    rows = [{k:v for k,v in p.items() if k not in ('date', 'updated')} for p in posts]
    rows += [i for i in index if SITE+i['u'] not in urls]
    return html, rows


def discover(lang, folder):
    """Identify posts by their primary video. Ignore links to related stories."""
    managed, by_id = {}, {}
    for path in sorted(Path(folder).glob('*/index.html')):
        slug = path.parent.name
        check(re.fullmatch('[a-z0-9-]+', slug), 'Unsafe article slug')
        html = local(path).read_bytes().decode()
        ids = VIDEO.findall(html.split('</head>',1)[0])
        if not ids:
            continue
        video = ids[0]
        check(len(ids) == 1 and video not in by_id, 'Ambiguous article for '+video)
        by_id[video] = slug
        signed = SIGN.search(html)
        if signed:
            check(sha256(html[:signed.start()].encode()).hexdigest() == signed[1],
                  'Review manual changes to episode notes: '+slug)
            managed[video] = html
    return by_id, managed


def feed_and_map(updates, posts, all_posts):
    feed = local('feed.xml')
    rss = feed.read_text('utf8')
    sitemap = local('sitemap.xml')
    xml = sitemap.read_text('utf8')
    if posts:
        entries = []
        urls = {SITE+p['u'] for p in posts}
        for item in re.findall(r'<item>.*?</item>', rss, re.S):
            node = ET.fromstring(item)
            if node.findtext('link') not in urls:
                entries.append((parsedate_to_datetime(node.findtext('pubDate')), item))
        for p in posts:
            url = SITE+p['u']
            date = datetime.fromisoformat(p['date'])
            item = (f'<item><title>{escape(p["t"])}</title><link>{url}</link><guid>{url}</guid>'
                    f'<pubDate>{format_datetime(date)}</pubDate><category>{p["c"]}</category>'
                    f'<description>{escape(p["d"])}</description></item>')
            entries.append((date, item))
        entries.sort(key=lambda x:x[0], reverse=True)
        items = '\n'.join(v for _,v in entries)
        if '<item>' in rss:
            rss = replace_once(rss, r'<item>.*</item>', items)
        else:
            rss = replace_once(rss, r'</channel>', items+'\n</channel>')
        rss = replace_once(rss, r'<lastBuildDate>.*?</lastBuildDate>',
                           '<lastBuildDate>'+format_datetime(max([entries[0][0]]+[
                               datetime.fromisoformat(p['updated']) for p in posts if p.get('updated')
                           ]))+'</lastBuildDate>')
        ET.fromstring(rss)
        updates[feed] = rss.encode()
    locations = [i.text for i in ET.fromstring(xml).findall('{*}url/{*}loc')]
    check(len(locations) == len(set(locations)), 'Duplicate sitemap entry')
    extra = []
    for p in all_posts:
        url = SITE+p['u']
        modified = max(p['dt'], p.get('updated', '')[:10])
        if url not in locations:
            extra.append(f'<url><loc>{url}</loc><lastmod>{modified}</lastmod></url>\n')
        elif p.get('updated'):
            xml = re.sub('(<loc>'+re.escape(url)+r'</loc><lastmod>)([\d-]+)',
                         lambda m:m[1]+max(m[2], modified), xml)
    if extra:
        xml = replace_once(xml, '</urlset>', ''.join(extra)+'</urlset>')
    if posts:
        xml = re.sub(r'(<loc>https://thequietworkshq\.com/(?:[a-z]{2}/)?(?:blog/)?</loc><lastmod>)([\d-]+)',
                     lambda m:m[1]+max(m[2], posts[0]['dt'], *(p.get('updated', '')[:10] for p in posts)), xml)
    ET.fromstring(xml)
    updates[sitemap] = xml.encode()


def prepare(rows, languages, catalog):
    """Plan every output before writing anything. Catch up the entire feed window."""
    updates, slugs, by_lang = {}, {}, {}
    covers = {r['id']:r for r in catalog}
    check(len(covers) == len(catalog), 'Duplicate cover identity')
    for lang, buttons in languages.items():
        prefix = '' if lang == 'en' else lang+'/'
        folder = prefix+'blog/'
        paths, managed = discover(lang, folder)
        shell = (Path(__file__).resolve().parent.parent / 'templates' / (lang+'-article.html')).read_text('utf8')
        for row in rows:
            _, video, title, _, _ = row
            if video in paths and video not in managed:
                continue
            slug = paths.setdefault(video, slug_for(title, video))
            path = local(folder+slug+'/index.html')
            check(not path.exists() or video in managed, 'Occupied blog URL: '+slug)
            if video in managed and '"articleBody":' in managed[video]:
                check(editorial(video), 'Missing reviewed text for '+video)
            large, _ = poster(covers.get(video))
            html = article(shell, lang, row, slug, large, buttons[1])
            managed[video] = html
            updates[path] = html.encode()
        slugs[lang] = paths[rows[0][1]]
        posts = []
        # Keep older notes discoverable even after they leave YouTube's feed window.
        for video, html in managed.items():
            info, = [json.loads(v) for v in LD.findall(html)]
            slug = paths[video]
            url = folder+slug+'/'
            check(info['url'] == SITE+url and VIDEO.findall(html) == [video], 'Post mismatch')
            date = info['datePublished']
            _, image = poster(covers.get(video))
            if 'articleBody' in info:
                text = info['articleBody']
            else:
                body = html.split('<div class="prose"', 1)[1].split('>', 1)[1].split('</div>', 1)[0]
                text = unescape(re.sub(r'<[^>]*>', ' ', body))
            keywords = ' '.join(text.split())[0:600]
            posts.append(dict(id=slug, video=video, t=info['headline'], d=info['description'], u=url,
                              c=info.get('articleSection', LABELS[lang][0]), s='', k=keywords,
                              updated=info.get('dateModified',''), dt=date[:10], dd=date[:10],
                              i=image, v=1, m=max(1, round(len(text.split())/200)), vd='', date=date))
        posts.sort(key=lambda p:p['date'], reverse=True)
        by_lang[lang] = posts
        blog = local(folder+'index.html')
        search = local(prefix+'search-index.json')
        html = blog.read_text('utf8')
        index = json.loads(search.read_bytes())
        if posts:
            html, index = listing(lang, html, posts, index)
            updates[blog] = html.encode()
            updates[search] = (json.dumps(index, ensure_ascii=False, separators=(',',':'))+'\n').encode()
        # Never publish an unlisted feature, nor a duplicate article under a different name.
        destinations = re.findall(r'data-dest="([a-z0-9-]+)"', html)
        urls = [p['u'] for p in index]
        for row in rows:
            slug = paths[row[1]]
            check(destinations.count(slug) == 1 and urls.count(folder+slug+'/') == 1,
                  'Missing or duplicate blog entry: '+folder+slug)
    feed_and_map(updates, by_lang['en'], [p for group in by_lang.values() for p in group])
    return updates, slugs


def validate(updates, paths, slugs, video):
    for lang, path in paths.items():
        home = updates[path].decode()
        folder = ('' if lang == 'en' else lang+'/')+'blog/'+slugs[lang]+'/'
        dest = local(folder+'index.html')
        post = updates[dest].decode() if dest in updates else dest.read_text('utf8')
        href = ('' if lang == 'en' else '../')+folder
        check(f'<h2 class="feature-title"><a href="{href}">' in home
              and f'class="btn btn-cream" href="{WATCH}{video}"' in home
              and f'data-yt="{video}"' in home and VIDEO.findall(post) == [video]
              and f'<iframe src="{EMBED}{video}?' in post, 'Homepage target mismatch: '+lang)


def verify_live(report):
    """Verify the actual Pages responses for changed outputs, including new articles."""
    from concurrent.futures import ThreadPoolExecutor
    import time
    from thumbnail_sync import get, targets
    expected = targets(feature_only=True)
    for name in Path(report).read_bytes().decode('ascii').split('\0'):
        if name:
            expected[name.removesuffix('index.html')] = local(name).read_bytes()
    def matches(path):
        try:
            return get(SITE+path) == expected[path]
        except (OSError, ValueError):
            return False
    pending = list(expected)
    with ThreadPoolExecutor(max_workers=5) as pool:
        for delay in [0, 20, 40, 70, 120, 180, 210]:
            if delay:
                time.sleep(delay)
            pending = [p for p, good in zip(pending, pool.map(matches, pending)) if not good]
            print('Verified',len(expected)-len(pending),'of',len(expected),'public URLs',flush=True)
            if not pending:
                return
    raise SystemExit('Stale or missing public routes: '+', '.join(pending))


if __name__ == '__main__':
    import sys
    verify_live(sys.argv[1])
