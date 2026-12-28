"""Build sourced film articles and their discovery links alongside the feature.

The website is a static export. Reuse its localized article shell, never its
editorial body or metadata. Only pages bearing our intact signature can refresh.
"""
from datetime import datetime, timezone
from email.utils import format_datetime, parsedate_to_datetime
from hashlib import sha256
from html import escape, unescape
import json
import episode_seo as seo
import film_article as films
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
/* Keep the film close to its title. The routes above it still let readers skip to the article. */
:root .post .post-head{padding:24px 0 114px}
:root .post .post-head .crumbs{margin-bottom:14px}
:root .post .post-head h1{margin-bottom:0}
:root .post .post-head .routes{gap:4px 18px;margin:12px 0 0}
/* Leave room for the sticky header and the entire frame on a short screen. */
@media(max-height:640px){
 :root .post #watch{scroll-margin-top:0}
 .post #watch .player{
  margin-inline:auto;
  max-width:max(280px,calc((100vh - var(--header) - 32px)*16/9));
  max-width:max(280px,calc((100svh - var(--header) - 32px)*16/9))
 }
}
.post .film-overview{margin-top:24px}
.post .film-overview .answer{margin:0 0 12px;color:var(--ink);line-height:1.55;font-size:clamp(17px,1.4vw,20px)}
.post .film-overview .meta{color:var(--muted);font-size:14px;line-height:1.7}
.post .film-overview .meta a{color:var(--accent);text-decoration:underline;text-underline-offset:.2em}
@media(max-width:540px){
 :root .post .post-head{padding:14px 0 110px}
 :root .post .post-head h1{font-size:clamp(1.625rem,8.25vw,2rem)}
 :root .post .post-head .crumbs{margin-bottom:10px}
 :root .post .post-head .routes{margin-top:10px;column-gap:14px}
 .post .film-overview{margin-top:18px}
}
.post-body{min-width:0;overflow-wrap:anywhere}.post-grid .toc{max-height:calc(100vh - 116px);overflow:auto}
.post .jump-small{display:none}.post .jump-small a{display:block;padding:6px 0}
.post .reader-note{padding:14px 18px;border-left:4px solid var(--amber);background:var(--cream);
color:var(--navy);border-radius:6px;line-height:1.55;font-size:1rem}
.post .reader-note a{color:inherit}.post .reader-credit{margin-top:2rem}
.post .worked-example{margin:24px 0;padding:18px 22px;border-left:4px solid #12695f;background:#e4f3ed;border-radius:6px;color:#112e30}
.post .worked-example h3{margin:0 0 .55em;color:inherit;line-height:1.35}
.post .worked-example p{margin:0 0 .6em;font-size:1em;line-height:1.6;color:inherit}
.post .worked-example p:last-child{margin-bottom:0}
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


def reader(doc, prose, with_chapters, *, lang='en', details=None):
    label, watch, chapter, contents, sources = seo.UI[lang][:5]
    links = [('watch', watch)]
    if with_chapters:
        links.append(('chapters', chapter))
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
        links.append(('episode-notes', label))
        content = '<div class="prose"><h2 id="episode-notes">'+label+'</h2>'+prose+'</div>'
        if details:
            links.append(('sources', sources))
            content += seo.chapter_sources(details, lang)
    nav = '<ol>'+''.join(f'<li><a href="#{slug}">{escape(name)}</a></li>' for slug,name in links)+'</ol>'
    grid = f"""<div class="wrap post-grid" lang="{lang}">
    <aside class="toc" aria-label="{contents}"><p class="toc-h">{contents}</p>{nav}</aside>
    <div class="post-body" id="story">
      <details class="jump-small"><summary>{contents}</summary>{nav}</details>
      {content}
    </div>
  </div>"""
    return alert, grid


def article(shell, lang, row, slug, image, watch, film_doc=None):
    date, video, title, intro, description = row
    label, blog, chapter_label = LABELS[lang]
    prefix = '' if lang == 'en' else lang+'/'
    url = SITE+prefix+'blog/'+slug+'/'
    stamp = date.astimezone(timezone.utc).isoformat()
    day = stamp[:10]
    doc = editorial(video) if not film_doc else None
    chapters = seo.chapter_list(description, CHAPTER)
    if film_doc:
        details = films.edition(film_doc, lang, chapters)
    else:
        details = None if doc else seo.edition(local, row, lang, chapters)
    text_lang = details.get('language', lang) if details else 'en'
    localized = details and details.get('localized',True)
    canonical = url if localized else SITE+'blog/'+slug+'/'
    duration = None
    if details:
        title, summary = details['title'], details['summary']
        chapters, duration = details['chapters'], details['duration']
        label = ((films.UI[lang][5] if text_lang==lang else STORY_LABEL[lang])
                 if film_doc else seo.UI[lang][0])
    elif doc:
        label, summary = STORY_LABEL[lang], doc['answer']
    else:
        summary = intro or seo.fallback(title)
    heading, short = escape(title), escape(summary)
    page = shell.replace(SHELL, slug)
    # Remove ALL of the original article, including structured data and tags.
    top, body = page.split('<main id="main">')
    _, tail = body.split('</main>')
    tail = LD.sub('', tail)
    top = replace_once(top, r'<title>.*?(?=<link rel="canonical")',
                       f'<title>{heading}</title>\n<meta name="description" content="{short}">')
    # An English article with translated navigation is still an English article.
    if not localized:
        top = re.sub(r'<link rel="alternate" hreflang="[^"]+" href="[^"]+">\s*', '', top)
        top = re.sub(r'<meta property="og:locale:alternate" content="[^"]+">\s*', '', top)
        top = re.sub(r'<meta property="og:locale" content="[^"]+">', '<meta property="og:locale" content="en_US">', top)
        top = top.replace(f'rel="canonical" href="{url}"', f'rel="canonical" href="{canonical}"')
        top = re.sub(r'<script>/\* send visitors whose browser.*?</script>', '', top, flags=re.S)
    width, height = (1200, 630) if image == 'img/og-default.jpg' else (1280, 720)
    image_alt = 'The Quiet Works' if image == 'img/og-default.jpg' else heading
    meta = f"""<meta property="og:url" content="{canonical}">
<meta property="og:title" content="{heading}">
<meta property="og:description" content="{short}">
<meta property="og:type" content="article">
<meta property="og:image" content="{SITE}{image}">
<meta property="og:image:width" content="{width}">
<meta property="og:image:height" content="{height}">
<meta property="og:image:alt" content="{image_alt}">
<meta property="og:video" content="{EMBED}{video}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{heading}">
<meta name="twitter:description" content="{short}">
<meta name="twitter:image" content="{SITE}{image}">
<meta name="twitter:image:alt" content="{image_alt}">
<meta name="twitter:site" content="@TheQuietWorksHQ">
<meta name="twitter:creator" content="@TheQuietWorksHQ">
<meta property="article:author" content="{SITE}about/">
<meta property="article:published_time" content="{stamp}">
<meta property="article:section" content="{label}">"""
    top = replace_once(top, r'<meta property="og:url".*?(?=<meta name="msvalidate\.01")', meta)
    # Keep the site's chapter cue handler for direct ?t= links.
    cue = re.search(r'<script>/\* \?t=SECONDS.*?</script>', body, re.S)
    check(cue and f'rel="canonical" href="{canonical}"' in top, 'Article shell changed')
    if film_doc:
        jump, _ = notes('\n'.join(t+' '+name for t, _, name in chapters), seo.UI[text_lang][2])
    elif details:
        jump, _ = notes('\n'.join(t+' '+name for t, _, name in chapters), chapter_label)
        paragraphs = ['<p>'+escape(line)+'</p>' for line in details['paragraphs']]
        if details['example']:
            paragraphs.insert(1, '<section class="worked-example"><h3>'+escape(details['exampleTitle'])+
                              '</h3><p>'+short+'</p><p>'+escape(details['example'])+'</p></section>')
        prose = ''.join(paragraphs)
    else:
        jump, prose = notes(description, chapter_label)
    jump = jump.replace('<details class="chapters"', '<details class="chapters" id="chapters"')
    intro_html = f'<p lang="{text_lang}" class="lead answer">{short}</p>' if doc or film_doc else ''
    if film_doc:
        alert = ''
        routes, reading = films.reading(details)
        reading += films.RETURN_LINKS
        top = top.replace('</head>', films.STYLE+'</head>')
    else:
        alert, reading = reader(doc, prose, bool(jump), lang=text_lang, details=details)
        routes = ('<p class="routes" lang="en"><a href="#watch">Watch the video</a> · '
                  '<a href="#story">Read the story</a> · <a href="#sources">Check the sources</a></p>') if doc else ''
    org = {'@type':'Organization','@id':SITE+'#org','name':'The Quiet Works','url':SITE}
    info = {'@context': 'https://schema.org', '@type': 'BlogPosting', 'headline': title,
            'description': summary, 'datePublished': stamp, 'url': canonical, 'inLanguage': text_lang,
            '@id':canonical+'#article', 'mainEntityOfPage':canonical, 'articleSection':label,
            'image': SITE+image, 'author':org, 'publisher':{'@id':SITE+'#org'}}
    film = seo.video_data(video, title, summary, stamp, canonical, image, chapters, duration)
    if film:
        info['video'] = film
    related = ''
    if details:
        if film_doc:
            info['citation'] = [ref['url'] for ref in details['bibliography']]
            info['articleBody'] = films.plain_body(details)
            if details['updated']:
                info['dateModified'] = details['updated']
        else:
            info['citation'] = [u for group in details['sources'].values() for u, _ in group]
        subjects = {r['u']:r['t'] for r in json.loads(local(prefix+'search-index.json').read_bytes())
                    if r['u'].startswith(prefix+'topics/')}
        links = []
        info['about'] = []
        for key in details['topics']:
            dest = prefix+'topics/'+key+'/'
            check(re.fullmatch(r'[a-z0-9-]+', key) and dest in subjects, 'Unknown topic '+key)
            links.append(f'<a href="../../topics/{key}/">{escape(subjects[dest])}</a>')
            info['about'].append({'@type':'Thing', 'name':subjects[dest], 'url':SITE+dest})
        related = ' · '+' · '.join(links) if links else ''
    crumbs = {'@context':'https://schema.org','@type':'BreadcrumbList','itemListElement':[
        {'@type':'ListItem','position':1,'name':'The Quiet Works','item':SITE+prefix},
        {'@type':'ListItem','position':2,'name':blog,'item':SITE+prefix+'blog/'},
        {'@type':'ListItem','position':3,'name':title,'item':canonical}]}
    duration_attr = f' data-duration="{duration}"' if duration else ''
    if doc:
        info['dateModified'] = doc['updated']
        info['articleSection'] = label
        info['articleBody'] = '\n\n'.join(p for s in doc['sections'] for p in s[2:])
    top = top.replace('</head>', READING_STYLE+'</head>')
    content = f"""<main id="main">
<article class="post">
  <header class="post-head"><div class="wrap narrow">
    <p class="crumbs"><a href="../">{blog}</a> · {label}</p>
    <h1 lang="{text_lang}">{heading}</h1>
    {alert}{routes}
  </div></header>
  <div class="wrap narrow video-wrap" id="watch">
    <div class="player">
      <iframe src="{EMBED}{video}?rel=0&amp;enablejsapi=1&amp;hl={lang}" loading="lazy" title="{heading}"
        allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
        referrerpolicy="strict-origin-when-cross-origin" allowfullscreen data-player{duration_attr}></iframe>
      {cue[0]}
    </div>
    <div class="film-overview">
      {intro_html}
      <p class="meta">The Quiet Works · <time datetime="{stamp}">{day}</time>{related}</p>
    </div>
    <div class="under-video"><a class="btn btn-line" href="{WATCH}{video}" rel="noopener" target="_blank">{watch}</a></div>
    {jump}
  </div>
  {reading}
  <div class="wrap narrow"><p class="under-video"><a class="btn btn-line" href="../">← {blog}</a></p></div>
</article>
{ld(info)}
{ld(crumbs)}
</main>"""
    html = re.sub(r'[ \t]+\n', '\n', (top+content+tail).rstrip())+'\n'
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
    before = re.sub(r'(<p class="count" data-count[^>]*>)[^<]*', lambda m:m[1]+seo.count_label(lang,count), before)
    before = re.sub(r'<li><button [^>]*data-cat="episode-notes".*?</li>', '', before)
    chip = (f'<li><button class="chip" type="button" data-cat="episode-notes" aria-pressed="false">'
            f'{label} <span class="n">{len(posts)}</span></button></li>')
    before = re.sub(r'(<ul class="chips" data-cat-chips.*?)(</ul>)',
                    lambda m:m[1]+chip+m[2], before, flags=re.S)
    root = '../' if lang == 'en' else '../../'
    if any(p.get('sources') for p in posts) and 'id="film-card-style"' not in before:
        before=before.replace('</head>','''<style id="film-card-style">
.card[data-sources]{display:flex;flex-direction:column}
.card[data-sources] .card-link{flex:1;height:auto}
.card[data-sources] .card-body{padding-bottom:.65rem}
.card-sources{margin:0 18px;padding:.75rem 0 1rem;border-top:1px solid var(--line);font-size:.94rem;font-weight:700}
</style></head>''')
    cards, summaries = [], []
    for p in posts:
        title, slug, date = escape(p['t']), p['id'], p['date']
        # Match site.js norm(). Removing all combining marks would change Japanese voiced characters.
        search = unicodedata.normalize('NFKC', ' '.join([p['t'],p['d'],p['k'],label])).lower()
        search = unicodedata.normalize('NFC', re.sub(r'[\u0300-\u036f]', '', unicodedata.normalize('NFD',search)))
        if lang in ('es','pt'):
            search = re.sub(r'\bpoquer\b','poker',search)
        image = p['i'] or 'img/og-default.jpg'
        if lang in ('es','pt') and re.search(r'\bpoker\b',search):
            search += ' poquer'
        count=p.get('sources')
        attr=' data-sources' if count else ''
        references=(f'<a class="card-sources" href="{root}{p["u"]}#sources">'
                    f'{films.UI[lang][1]} ({count}) →</a>') if count else ''
        cards.append(f"""<div class="cell" data-date="{date}" data-min="{p['m']}" data-text="{escape(search)}">
<article class="card" data-cat="episode-notes" data-sub=""{attr}>
  <a class="card-link" href="{root}{p['u']}" data-dest="{slug}">
    <div class="thumb"><img src="{root}{image}" {seo.card_dimensions(image)} alt="" loading="lazy"></div>
    <div class="card-body"><p class="eyebrow">{escape(p['c'])}</p><h3 lang="{p['lang']}">{title}</h3>
    <p class="card-desc" lang="{p['lang']}">{escape(p['d'])}</p>
    <p class="meta"><time datetime="{date}">{p['dt']}</time> · {p['m']} {seo.UI[lang][5]}</p></div>
  </a>{references}
</article></div>""")
        summaries.append({'@type':'BlogPosting', 'headline':p['t'], 'url':p['canonical'],
                          '@id':p['canonical']+'#article', 'description':p['d'],
                          'datePublished':date, 'inLanguage':p['lang'],
                          'image':p['film']['thumbnailUrl'] if p['film'] else SITE+'img/og-default.jpg',
                          'author':{'@type':'Organization','@id':SITE+'#org','name':'The Quiet Works','url':SITE}})
    html = before+start+'<!-- notes:start -->'+''.join(cards)+'<!-- notes:end -->'+grid
    html += '  </div>\n  <p class="empty"'+after
    urls = {p['url'] for p in summaries} | {SITE+p['u'] for p in posts} | {SITE+'blog/'+p['id']+'/' for p in posts}
    def update_ld(match):
        data = json.loads(match[1])
        if data.get('@type') != 'Blog':
            return match[0]
        data['blogPost'] = summaries+[s for s in data['blogPost'] if s['url'] not in urls]
        return ld(data)
    html = LD.sub(update_ld, html)
    rows = [{k:v for k,v in p.items() if k not in ('date','updated','canonical','translated','film','assigned')} for p in posts]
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
    # Rewrite only known, signed entries. Never remove an independently authored URL.
    managed = {SITE+p['u']:seo.article_map(p) for p in all_posts}
    managed.update(seo.topic_entries(updates,local,all_posts,xml))
    def update_entry(match):
        location = unescape(re.search(r'<loc>([^<]+)</loc>', match[0])[1])
        return managed.pop(location, match[0])
    xml = re.sub(r'<url>.*?</url>\s*', update_entry, xml, flags=re.S)
    xml = replace_once(xml, '</urlset>', ''.join(managed.values())+'</urlset>')
    ET.fromstring(xml)
    updates[sitemap] = xml.encode()


def companions(rows):
    """Validate all available editions before any page or image is written."""
    docs={}
    for row in rows:
        video=row[1]
        doc=films.read(local,video)
        if doc:
            films.validate(doc,row,seo.chapter_list(row[4],CHAPTER))
            docs[video]=doc
    return docs


def film_search_terms(markup):
    """Index visible labels on both new and archived companions without copying their whole text."""
    headings = re.findall(r'<section id="part-\d+"><a [^>]+>[^<]*</a><h2>([^<]+)</h2>', markup)
    sources = re.findall(r'<span class="origin">([^<]+)</span><a [^>]*>([^<]+)</a>', markup)
    labels = [*headings, *(text for pair in sources for text in pair)]
    return ' '.join(dict.fromkeys(' '.join(unescape(text).split()) for text in labels))


def add_video_titles(posts, index, rows, catalog):
    """Use the public upload title for search even when the companion has its own headline."""
    # A cover can arrive late, and its title may predate a rename. Prefer the
    # public feed, then the last indexed title for the same video, then the cover.
    titles = {row['id']: row.get('title') for row in catalog if row.get('kind') == 'long'}
    titles.update((row['video'], row['videoTitle']) for row in index
                  if row.get('video') and row.get('videoTitle'))
    titles.update((row[1], row[2]) for row in rows)
    for post in posts:
        title = titles.get(post['video'])
        if not isinstance(title, str) or not title.strip() or len(title) > 250:
            continue
        title = ' '.join(title.split())
        post['videoTitle'] = title
        if title.lower() not in (post['t'] + ' ' + post['k']).lower():
            post['k'] += ' ' + title


def add_primary_headlines(posts, originals):
    """Keep the English article searchable after the public video is renamed."""
    names = {post['video']: post['t'] for post in originals}
    for post in posts:
        name = names.get(post['video'])
        if not name:
            continue
        name = ' '.join(name.split())
        if name and name.casefold() not in (post['t'] + ' ' + post['k']).casefold():
            post['k'] += ' ' + name


def video_clock(video):
    """Format the publisher's ISO 8601 runtime separately from the article's reading time."""
    value = (video or {}).get('duration') or ''
    match = re.fullmatch(r'PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?', value)
    if not match:
        return ''
    hours, minutes, seconds = (int(t or 0) for t in match.groups())
    total = (hours * 60 + minutes) * 60 + seconds
    if not total:
        return ''
    hours, rest = divmod(total, 3600)
    minutes, seconds = divmod(rest, 60)
    return f'{hours}:{minutes:02d}:{seconds:02d}' if hours else f'{minutes}:{seconds:02d}'


def prepare(rows, languages, catalog, *, companions_by_id=None):
    """Plan every output before writing anything. Catch up the entire feed window."""
    updates, slugs, by_lang = {}, {}, {}
    if companions_by_id is None:
        companions_by_id=companions(rows)
    covers = {r['id']:r for r in catalog}
    check(len(covers) == len(catalog), 'Duplicate cover identity')
    # Resolve the current English headlines first, even for reordered language settings.
    for lang, buttons in sorted(languages.items(), key=lambda pair: pair[0] != 'en'):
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
            film_doc = companions_by_id.get(video)
            if video in managed and 'data-film-article=' in managed[video]:
                check(film_doc, 'Missing complete companion for '+video)
            elif video in managed and '"articleBody":' in managed[video]:
                check(editorial(video), 'Missing reviewed text for '+video)
            large, _ = poster(covers.get(video))
            html = article(shell, lang, row, slug, large, buttons[1], film_doc)
            managed[video] = html
            updates[path] = html.encode()
        slugs[lang] = paths[rows[0][1]]
        posts = []
        # Keep older notes discoverable even after they leave YouTube's feed window.
        for video, html in managed.items():
            info, = [data for data in map(json.loads, LD.findall(html)) if data.get('@type') == 'BlogPosting']
            slug = paths[video]
            url = folder+slug+'/'
            canonical = info['url']
            check(canonical in (SITE+url,SITE+'blog/'+slug+'/') and VIDEO.findall(html) == [video]
                  and f'rel="canonical" href="{canonical}"' in html, 'Post mismatch')
            date = info['datePublished']
            _, image = poster(covers.get(video))
            if 'articleBody' in info:
                text = info['articleBody']
            else:
                body = html.split('<div class="prose"', 1)[1].split('>', 1)[1].split('</div>', 1)[0]
                text = unescape(re.sub(r'<[^>]*>', ' ', body))
            # The body excerpt is bounded. Keep later chapter names and the assigned topics searchable too.
            chapters = (info.get('video') or {}).get('hasPart', [])
            labels = [term['name'] for term in [*info.get('about', []), *chapters] if term.get('name')]
            keywords = ' '.join([' '.join(text.split())[:600], *dict.fromkeys(labels)])
            topics = [s['url'].rstrip('/').split('/')[-1] for s in info.get('about',[])
                      if s.get('url','').startswith(SITE+prefix+'topics/')]
            language = info.get('inLanguage','en')
            assigned = tuple(topics)
            if not topics:
                topics = seo.topics_for(info['headline'],info['description'])
            check(set(topics) <= set(seo.TOPICS), 'Unknown topic in '+url)
            minutes = len(text)/500 if language == 'ja' else len(text.split())/200
            source_count = len(info.get('citation',[])) if 'data-film-article=' in html else 0
            if source_count:
                keywords += ' ' + info['articleSection'] + ' ' + film_search_terms(html)
            posts.append(dict(id=slug, video=video, t=info['headline'], d=info['description'], u=url,
                              **({'sources':source_count} if source_count else {}),
                              lang=language, canonical=canonical, film=info.get('video'),
                              translated=bool(info.get('citation') and 'hreflang="x-default"' in html),
                              topics=topics, assigned=assigned,
                              c=info.get('articleSection', LABELS[lang][0]), s='', k=keywords,
                              updated=info.get('dateModified',''), dt=date[:10], dd=date[:10],
                              i=image, v=1, m=max(1, round(minutes)), vd=video_clock(info.get('video')), date=date))
        posts.sort(key=lambda p:p['date'], reverse=True)
        by_lang[lang] = posts
        blog = local(folder+'index.html')
        search = local(prefix+'search-index.json')
        html = blog.read_text('utf8')
        index = json.loads(search.read_bytes())
        if posts:
            add_video_titles(posts, index, rows, catalog)
            if lang != 'en':
                add_primary_headlines(posts, by_lang.get('en', ()))
            html, index = listing(lang, html, posts, index)
            updates[blog] = html.encode()
            updates[search] = (json.dumps(index, ensure_ascii=False, separators=(',',':'))+'\n').encode()
            seo.galleries(updates, local, prefix, posts)
        # Never publish an unlisted feature, nor a duplicate article under a different name.
        destinations = re.findall(r'data-dest="([a-z0-9-]+)"', html)
        urls = [p['u'] for p in index]
        for row in rows:
            slug = paths[row[1]]
            check(destinations.count(slug) == 1 and urls.count(folder+slug+'/') == 1,
                  'Missing or duplicate blog entry: '+folder+slug)
    feed_and_map(updates, by_lang['en'], [p for group in by_lang.values() for p in group])
    return updates, slugs, by_lang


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
        # The source record is committed with the released article. It has no
        # Pages route. The seven rendered versions are checked below instead.
        if re.fullmatch(r'\.github/episode-details/[A-Za-z0-9_-]{11}\.json', name):
            continue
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
