"""Episode-level metadata for the static export. No external APIs or new jobs."""
from hashlib import sha256
from html import escape, unescape
import json
import re

ORIGIN = 'https://thequietworkshq.com/'
LANGS = ('en', 'es', 'pt', 'fr', 'de', 'id', 'ja')
# Page labels, source list, and navigation belong to the language of the text.
UI = {
    'en': ('Episode notes', 'Watch the video', 'Video chapters', 'On this page', 'Sources by chapter', 'min read', 'story', 'stories'),
    'de': ('Folgenotizen', 'Video ansehen', 'Videokapitel', 'Auf dieser Seite', 'Quellen nach Kapitel', 'Min. Lesezeit', 'Geschichte', 'Geschichten'),
    'es': ('Notas del episodio', 'Ver el vídeo', 'Capítulos del vídeo', 'En esta página', 'Fuentes por capítulo', 'min de lectura', 'historia', 'historias'),
    'fr': ('Notes de l’épisode', 'Voir la vidéo', 'Chapitres de la vidéo', 'Sur cette page', 'Sources par chapitre', 'min de lecture', 'histoire', 'histoires'),
    'id': ('Catatan episode', 'Tonton video', 'Bab video', 'Di halaman ini', 'Sumber per bab', 'menit baca', 'cerita', 'cerita'),
    'ja': ('エピソードノート', '動画を見る', 'チャプター', '目次', 'チャプター別の出典', '分で読めます', '件の記事', '件の記事'),
    'pt': ('Notas do episódio', 'Assistir ao vídeo', 'Capítulos do vídeo', 'Nesta página', 'Fontes por capítulo', 'min de leitura', 'história', 'histórias'),
}


def count_label(lang, count):
    return str(count) + ('' if lang == 'ja' else ' ') + UI[lang][6 if count == 1 else 7]


def snippet(title, description):
    """Prefer whole sentences from the opening. Never use a timestamp or URL as the snippet."""
    first = description.strip().splitlines()[0].strip() if description.strip() else ''
    first = ' '.join(first.split())
    if len(first) < 20 or re.search(r'https?:|www\.|#|\d+:\d+|[<>]', first, re.I):
        return ''
    # A 220+ character first paragraph used to make both the feed and description repeat the title.
    if len(first) > 175:
        stops = [m.end() for m in re.finditer(r'[.!?](?=\s|$)', first) if 45 <= m.end() <= 175]
        if not stops:
            return ''
        first = first[:stops[-1]]
    norm = lambda value: re.sub(r'\W+', '', value).casefold()
    return first if norm(first) != norm(title) else ''


def fallback(title):
    return 'Watch “'+title+'” on The Quiet Works and read the episode notes.'


def chapter_list(description, pattern):
    pairs = []
    for line in description.splitlines():
        m = pattern.fullmatch(line.strip())
        if not m:
            continue
        stamp, name = m.groups()
        offset = 0
        for number in stamp.split(':'):
            offset = offset * 60 + int(number)
        pairs.append((stamp, offset, name))
    return pairs


def edition(local, row, lang, chapters):
    """A translation is usable only for the exact source from which it was made."""
    _, video, title, _, description = row
    if not re.fullmatch('[A-Za-z0-9_-]{11}', video):
        raise ValueError('Invalid episode ID')
    file = local('.github/episode-details/'+video+'.json')
    if not file.is_file():
        return None
    meta = json.loads(file.read_bytes())
    if meta['id'] != video:
        raise ValueError('Wrong metadata owner for '+video)
    if sha256((title+'\n'+description).encode()).hexdigest() != meta['sourceSHA256']:
        # Keep the changed public text visible. Do not resurrect a stale alternate or a stale source.
        return None
    ed = meta['editions'].get(lang)
    original = description.split('\n\nChapters\n', 1)[0].strip().split('\n\n')
    offsets = [c[1] for c in chapters]
    if (not ed or set(meta['editions']) != set(LANGS) or len(ed['references']) != len(meta['sources'])
            or not ed['summary'].strip() or type(meta['duration']) is not int
            or offsets != sorted(set(offsets)) or '\n\nChapters\n' not in description
            or not meta['sources'] or not meta['topics'] or not set(meta['topics']) <= set(TOPICS)
            or not 1 <= meta['duration'] <= 28800 or not chapters or chapters[-1][1] >= meta['duration']):
        raise ValueError('Incomplete episode metadata for '+video)
    if lang != 'en' and (not ed['title'].strip() or len(ed['chapters']) != len(chapters)
                         or len(ed['paragraphs']) != len(original)
                         or not all(p.strip() for p in ed['paragraphs']+ed['chapters'])):
        raise ValueError('Incomplete translation for '+video)
    names = ed.get('chapters', [c[2] for c in chapters])
    localized = [(stamp, offset, name) for (stamp, offset, _), name in zip(chapters, names)]
    sources = {}
    for (start, url), label in zip(meta['sources'], ed['references']):
        if (start not in {c[1] for c in chapters} or not label.strip()
                or not re.fullmatch(r'https://[A-Za-z0-9.-]+/[^\s<>"\\]*', url)):
            raise ValueError('Invalid episode source')
        sources.setdefault(start, []).append((url, label))
    # Do not silently remove a reference when updating a localized edition.
    if not set(re.findall(r'(?m)^https://\S+', description)) <= {u for _, u in meta['sources']}:
        raise ValueError('One or more episode sources missing for '+video)
    if bool(ed.get('exampleTitle','').strip()) != bool(ed.get('example','').strip()):
        raise ValueError('Partial example for '+video)
    return dict(title=ed.get('title', title), summary=ed['summary'], duration=meta['duration'],
                exampleTitle=ed.get('exampleTitle',''), example=ed.get('example',''),
                paragraphs=ed.get('paragraphs', original), chapters=localized, sources=sources,
                topics=meta['topics'])


def chapter_sources(details, lang):
    sections = []
    for stamp, offset, name in details['chapters']:
        sources = details['sources'].get(offset)
        if not sources:
            continue
        links = ''.join(f'<li><a href="{escape(url)}" rel="noopener noreferrer">{escape(label)}</a></li>'
                        for url, label in sources)
        sections.append(f'<h3><a href="?t={offset}#watch" data-seek="{offset}">'
                        f'{stamp} · {escape(name)}</a></h3><ul>{links}</ul>')
    return '<section class="sources" id="sources"><h2>'+UI[lang][4]+'</h2>'+''.join(sections)+'</section>'


def video_data(video, title, summary, stamp, url, image, chapters, duration=None):
    # Site artwork is a valid share-card fallback but is not a thumbnail of the actual film.
    if image == 'img/og-default.jpg':
        return None
    result = {'@type':'VideoObject', '@id':url+'#video', 'name':title, 'description':summary,
              'uploadDate':stamp, 'thumbnailUrl':ORIGIN+image, 'inLanguage':'en',
              'embedUrl':'https://www.youtube.com/embed/'+video,
              'publisher':{'@id':ORIGIN+'#org','@type':'Organization','name':'The Quiet Works','url':ORIGIN}}
    if duration:
        result['duration'] = f'PT{duration//60}M{duration%60}S'
    offsets = [c[1] for c in chapters]
    if (len(offsets) >= 2 and sorted(set(offsets)) == offsets
            and all(value <= 99999 for value in offsets) and (not duration or offsets[-1] < duration)):
        clips = []
        for i, (_, seconds, name) in enumerate(chapters):
            clip = {'@type':'Clip','name':name,'startOffset':seconds,'url':url+'?t='+str(seconds)}
            end = offsets[i+1] if i+1 < len(offsets) else duration
            if end is not None:
                clip['endOffset'] = end
            clips.append(clip)
        result['hasPart'] = clips
    return result


def alternates(slug):
    links = {lang:ORIGIN+('' if lang == 'en' else lang+'/')+'blog/'+slug+'/' for lang in LANGS}
    links['x-default'] = links['en']
    return links


def dated_sitemap(previous, generated, changed, date):
    """Keep stable dates, including those newer than YouTube's own upload date."""
    if not re.fullmatch(r'\d{4}-\d\d-\d\d', date):
        raise ValueError('Expected an ISO date')
    prior = dict(re.findall(r'<url><loc>([^<]+)</loc><lastmod>([\d-]+)</lastmod>', previous))
    touched = {ORIGIN + name.removesuffix('index.html') for name in changed if name.endswith('index.html')}

    def stamp(match):
        prefix, loc, generated_date = match.groups()
        candidates = [prior.get(loc, ''), generated_date or '', date if loc in touched else '']
        value = max(candidates)
        return prefix + ('<lastmod>' + value + '</lastmod>' if value else '')

    return re.sub(r'(<url><loc>([^<]+)</loc>)(?:<lastmod>([\d-]+)</lastmod>)?', stamp, generated)


def article_map(post):
    loc = ORIGIN+post['u']
    if post['canonical'] != loc:
        return ''
    modified = max(post['dt'], post.get('updated', '')[:10])
    lines = [f'<url><loc>{loc}</loc><lastmod>{modified}</lastmod>']
    if post['translated']:
        for code, href in alternates(post['id']).items():
            lines.append(f'<xhtml:link rel="alternate" hreflang="{code}" href="{href}"/>')
    data = post['film']
    if data and data.get('thumbnailUrl') != ORIGIN+'img/og-default.jpg':
        # Reuse the verified poster already shown for this episode. Never list the site logo here.
        lines.append('<image:image><image:loc>'+escape(data['thumbnailUrl'])+'</image:loc></image:image>')
        fields = [('thumbnail_loc', data['thumbnailUrl']), ('title', data['name']),
                  ('description', data.get('description',post['d'])[:2048]),
                  ('player_loc',data['embedUrl']), ('publication_date',data['uploadDate'])]
        match = re.fullmatch(r'PT(\d+)M(\d+)S', data.get('duration',''))
        if match:
            fields.append(('duration', str(int(match[1])*60+int(match[2]))))
        lines.append('<video:video>')
        lines.extend(f'<video:{tag}>{escape(value)}</video:{tag}>' for tag,value in fields)
        lines.append('</video:video>')
    return '\n'.join(lines+['</url>'])+'\n'

# Same topic rules as the original client catalog. Store the result on the row so
# a translated title doesn't cause an episode to vanish from the matching topic.
TOPIC_RULES = {
    'science':re.compile(r'\b(planet|galaxy|galaxies|black holes?|earth|ocean|space|quantum|science|asteroid|weather|volcano|stars?|animals?|insects?|sun|gravity|nature)\b', re.I),
    'technology':re.compile(r'\b(artificial intelligence|AI|smartphones?|phones?|internet|computer|wifi|wi-fi|tracking|software|chatgpt|digital|technology|cloud|bluetooth|microchips?|pixels?|RFID)\b', re.I),
    'money-and-business':re.compile(r'\b(bank|payment|cash|atm|poker|casino|money|business|refund|credit card|debit card|insurance|inflation|stock market|price|dollars?|debt|taxes|paychecks?)\b', re.I),
    'engineering':re.compile(r'\b(machines?|construction|elevators?|bridges?|skyscrapers?|engineers?|engineering|tunnels?|steam engines?|manufacturing|mechanism|factory|building|electric grid|power plants?)\b', re.I),
    'travel-and-transport':re.compile(r'\b(airports?|planes?|airplanes?|airline|runway|aircraft|flight|packing|hotels?|passports?|trains?|transportation|traffic|roads?|cars?|luggage|baggage|suitcase|subway|travel|ships?)\b', re.I),
    'human-body-and-health':re.compile(r'\b(brain|health|medicine|dreams?|sleep|body|nerves?|memory|virus|diseases?|cells?|doctors?|hospitals?|muscles?|heart|skin|vaccines?)\b', re.I),
    'history':re.compile(r'\b(history|historic|ancient|medieval|century|ages|archaeology)\b', re.I),
    'true-stories':re.compile(r'\b(true story|true stories|real events?|unsolved|happened to)\b', re.I),
    'food-and-drink':re.compile(r'\b(bake|food|bread|coffee|restaurants?|cooking|kitchen|drinks?|tea|flour|ingredients?|fruit)\b', re.I),
    'politics':re.compile(r'\b(elections?|ballots?|vote|voter|politics|political|candidate|parliament)\b', re.I),
    'society-and-government':re.compile(r'\b(society|emergency|government|911|cities|municipal|court|judges?|public services?|laws?|fire stations?)\b', re.I),
    'culture-and-entertainment':re.compile(r'\b(movies?|theat(re|er)|cinema|sports?|concerts?|musicians?|games?|stadium|entertainment|culture|television)\b', re.I),
}
TOPICS = (*TOPIC_RULES,'everyday-life')


# These are the seven collections intentionally omitted until an episode covers them.
# Independently maintained or primary pages are never opted in by keyword matching.
SECONDARY = ('history', 'true-stories', 'food-and-drink', 'politics',
             'society-and-government', 'culture-and-entertainment', 'everyday-life')
LOCALES = dict(zip(LANGS, ('en_US', 'es_ES', 'pt_BR', 'fr_FR', 'de_DE', 'id_ID', 'ja_JP')))
TOPIC_MARK = '<!-- episode-topic -->'
DISCOVERABLE = 'index,follow,max-image-preview:large,max-snippet:-1,max-video-preview:-1'


def topic_entries(updates, local, posts, xml):
    """Publish reciprocal discovery links only with a sourced, explicitly assigned film in every language."""
    subjects = {}
    for post in posts:
        if (post['translated'] and post['film'] and post['canonical'] == ORIGIN + post['u']
                and post['lang'] in LANGS):
            for topic in post['assigned']:
                subjects.setdefault((topic, post['video']), set()).add(post['lang'])
    ready = {key for (key, _), languages in subjects.items() if languages == set(LANGS)}
    managed = {}
    prior = {re.search(r'<loc>([^<]+)</loc>', block)[1]: block
             for block in re.findall(r'<url>.*?</url>', xml, re.S)}
    for key in SECONDARY:
        routes = {lang: ('' if lang == 'en' else lang + '/') + 'topics/' + key + '/' for lang in LANGS}
        pages = {}
        for lang, route in routes.items():
            page = local(route + 'index.html')
            if page.is_file():
                raw = updates[page].decode('utf8') if page in updates else page.read_text('utf8')
                if TOPIC_MARK in raw:
                    pages[lang] = (page, raw)
        if not pages:
            continue
        if set(pages) != set(LANGS):
            raise ValueError('Incomplete managed topic set: ' + key)
        links = {code: ORIGIN + route for code, route in routes.items()}
        links['x-default'] = links['en']
        active = key in ready
        robots = DISCOVERABLE if active else 'noindex,follow'
        head = TOPIC_MARK + '\n<meta name="robots" content="' + robots + '">'
        if active:
            head += ''.join(f'\n<link rel="alternate" hreflang="{code}" href="{url}">' for code, url in links.items())
        for lang, (page, raw) in pages.items():
            loc = links[lang]
            if (f'<link rel="canonical" href="{loc}">' not in raw or raw.count(TOPIC_MARK) != 1
                    or (active and '<section data-long-list>' not in raw)):
                raise ValueError('Inconsistent topic page: ' + loc)
            block = (re.escape(TOPIC_MARK) + r'\n<meta name="robots" content="(?:noindex,follow|'
                     + re.escape(DISCOVERABLE) + r')">(?:\n<link rel="alternate" hreflang="[^"]+" href="[^"]+">)*')
            html, count = re.subn(block, lambda m: head, raw)
            locale = '<meta property="og:locale" content="' + LOCALES[lang] + '">'
            if count != 1 or html.count(locale) != 1 or html.count('rel="alternate" hreflang=') != (8 if active else 0):
                raise ValueError('Review topic metadata: ' + loc)
            html = re.sub(r'\n<meta property="og:locale:alternate" content="[^"]+">', '', html)
            if active:
                others = ''.join(f'\n<meta property="og:locale:alternate" content="{v}">'
                                 for k, v in LOCALES.items() if k != lang)
                html = html.replace(locale, locale + others)
            if html != raw:
                updates[page] = html.encode('utf8')
            if loc in prior and TOPIC_MARK not in prior[loc]:
                raise ValueError('Independently maintained topic in the sitemap: ' + loc)
            if active:
                siblings = ''.join(f'\n<xhtml:link rel="alternate" hreflang="{k}" href="{v}"/>'
                                   for k, v in links.items())
                managed[loc] = f'<url><loc>{loc}</loc>{TOPIC_MARK}{siblings}\n</url>\n'
            elif loc in prior:
                managed[loc] = ''
    return managed


def topics_for(title, description):
    return [key for key, pattern in TOPIC_RULES.items() if pattern.search(title+' '+description)] or ['everyday-life']


def card_dimensions(src):
    # The temporary site artwork has a different ratio from a registered video cover.
    return 'width="1200" height="630"' if src == 'img/og-default.jpg' else 'width="640" height="360"'


def gallery_card(post, root):
    src = post['i'] or 'img/og-default.jpg'
    title, name = escape(post['t']), escape(post['c'])
    return (f'<article class="card"><a class="card-link" href="{root}{post["u"]}" data-dest="{post["id"]}">'
            f'<div class="thumb"><img src="{root}{src}" {card_dimensions(src)} alt="" loading="lazy" decoding="async"></div>'
            f'<div class="card-body"><p class="eyebrow">{name}</p><h3 lang="{post["lang"]}">{title}</h3>'
            f'<time class="meta" datetime="{post["dt"]}">{post["dt"]}</time></div></a></article>')


def home_archive(markup, lang, featured, posts):
    """Show up to three other public films before the optional catalog arrives."""
    root = '' if lang == 'en' else '../'
    prior = [row for row in posts if row['video'] != featured][:3]
    cards = ''.join(gallery_card(row, root) for row in prior)
    section = re.compile(
        r'(<section class="section archive" data-gallery="home")(?: hidden)?'
        r'(><div class="wrap"><div class="section-head">[^<]*<h2>[^<]+</h2>'
        r'<a class="more" [^>]+>[^<]+</a></div><div class="grid" data-full>)'
        r'(.*?)(</div></div></section>)', re.S)
    found = list(section.finditer(markup))
    if len(found) != 1:
        raise ValueError('Check the homepage archive in ' + lang)
    match = found[0]
    if re.sub(r'<article class="card"><a class="card-link" [^>]*data-dest="[^"]+">.*?</a></article>',
              '', match[3], flags=re.S).strip():
        raise ValueError('Unexpected content in the homepage archive in ' + lang)
    hidden = '' if cards else ' hidden'
    return markup[:match.start()] + match[1] + hidden + match[2] + cards + match[4] + markup[match.end():]


def topic_preview(markup, key, items):
    """Use a real local episode in a topic preview. Retain the editor's copy as the fallback."""
    fallback = re.search(r' data-topic-summary="([^"]+)"', markup)
    if not fallback:
        return markup, None
    description = unescape(fallback[1])
    lead = re.search(r'<p class="lead">([^<]+)</p>', markup)
    heading = re.search(r'<h2 class="sec-h">([^<]+)</h2>', markup)
    # The gallery is in date order. A search keyword or an English-only fallback isn't a local edition.
    episode = next((p for p in items if key in p.get('assigned', ()) and p.get('film')
                    and p.get('translated') and p['canonical'] == ORIGIN + p['u']), None)
    if episode and lead and heading:
        suggestion = f'{unescape(lead[1])} {unescape(heading[1])} · {episode["t"]}'
        if len(suggestion) <= 160:
            description = suggestion
    pattern = r'(<meta (?:name="description"|property="og:description"|name="twitter:description") content=")[^"]*(">)'
    markup, count = re.subn(pattern, lambda m: m[1]+escape(description)+m[2], markup)
    if count != 3:
        raise ValueError('Review topic preview fields: '+key)
    return markup, description


def galleries(updates, local, prefix, posts):
    """Expose the same published episodes to readers with or without JavaScript."""
    for key in ('videos', *TOPICS):
        videos = key == 'videos'
        folder = prefix+('videos/' if videos else 'topics/'+key+'/')
        page = local(folder+'index.html')
        if not page.exists():
            continue
        raw = page.read_text('utf8')
        items = posts if videos else [p for p in posts if key in p['topics']]
        if not items and '<section hidden data-long-list>' in raw:
            continue
        marker = 'data-gallery="videos"' if videos else 'data-gallery="topic" data-kind="'+key+'"'
        if marker not in raw:
            raise ValueError('Unexpected gallery template: '+folder)
        root = '../'*folder.count('/')
        content = ''.join(gallery_card(p,root) for p in items)
        hidden = '' if content else ' hidden'
        pattern = (r'<section(?: hidden)? data-long-list>(<h2 class="sec-h">[^<]+</h2>)'
                   r'<div class="grid" data-full>.*?</div></section>')
        html, n = re.subn(pattern, lambda m: '<section'+hidden+' data-long-list>'+m[1]+
                          '<div class="grid" data-full>'+content+'</div></section>',raw,flags=re.S)
        if n != 1:
            raise ValueError('Missing or repeated episode grid in '+folder)
        if videos and items:
            html = re.sub(r'  <div data-previews>.*?(?=  <section data-long-list>)','',html,flags=re.S)
        summary = None
        if not videos:
            html, summary = topic_preview(html, key, items)
        def collection(match):
            data = json.loads(match[1])
            if data.get('@type') != 'CollectionPage':
                return match[0]
            if summary is not None:
                data['description'] = summary
            if items:
                data['mainEntity'] = {'@type':'ItemList','numberOfItems':len(items),
                    'itemListElement':[{'@type':'ListItem','position':n,'name':p['t'],'url':p['canonical']}
                                       for n,p in enumerate(items,1)]}
            else:
                data.pop('mainEntity',None)
            return '<script type="application/ld+json">'+json.dumps(data,ensure_ascii=False).replace('<',r'\u003c')+'</script>'
        html = re.sub(r'<script type="application/ld\+json">(.*?)</script>',collection,html,flags=re.S)
        if html != raw:
            updates[page] = html.encode()
