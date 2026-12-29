"""A companion is written for a particular full film, never synthesized from feed copy."""
from datetime import datetime, timezone
from hashlib import sha256
from html import escape
import json
import re
from urllib.parse import parse_qsl, urlsplit

import episode_seo as seo

FORMAT = 'film-article-v1'
CITE = re.compile(r'\[([0-9]+)\]')
UI = {
    'en': ('Read the article', 'All sources', 'Back to the article', 'Source', 'Back to sources', 'True story'),
    'es': ('Leer el artículo', 'Todas las fuentes', 'Volver al artículo', 'Fuente', 'Volver a las fuentes', 'Historia real'),
    'fr': ('Lire l’article', 'Toutes les sources', 'Revenir à l’article', 'Source', 'Revenir aux sources', 'Histoire vraie'),
    'de': ('Artikel lesen', 'Alle Quellen', 'Zurück zum Artikel', 'Quelle', 'Zurück zu den Quellen', 'Wahre Geschichte'),
    'pt': ('Ler o artigo', 'Todas as fontes', 'Voltar ao artigo', 'Fonte', 'Voltar às fontes', 'História real'),
    'id': ('Baca artikel', 'Semua sumber', 'Kembali ke artikel', 'Sumber', 'Kembali ke sumber', 'Kisah nyata'),
    'ja': ('記事を読む', 'すべての出典', '本文に戻る', '出典', '出典に戻る', '実話'),
}
STYLE = """<style>
.post .routes{display:flex;gap:.35rem 1.2rem;flex-wrap:wrap}
.post .routes a{min-height:32px;display:inline-flex;align-items:center;text-underline-offset:.23em}
.post .film-text h2{line-height:1.22;margin:.2em 0 .65em;overflow-wrap:break-word}
.film-text section+section{margin-top:2.35em}
.film-text .scene-link{font-size:.86rem;font-weight:700;font-variant-numeric:tabular-nums;text-decoration:none}
.film-text .scene-link:hover,.post .ref:hover{text-decoration:underline}
.post .film-text .ref{color:#005f59;padding:3px 2px;font-size:.83em;font-variant-numeric:tabular-nums}
.post .film-text .ref:focus-visible,.post .sources a:focus-visible{outline:3px solid #00776f;outline-offset:3px}
.post .film-text p{margin:0 0 1.05em}
.post .sources.by-chapter{border-top:1px solid var(--line);padding-top:2rem}
.post .sources.by-chapter h3{font-size:1.07rem;line-height:1.45;margin:1.9em 0 .45em}
.post .sources.by-chapter ol{padding:0;margin:.4rem 0 0;list-style:none}
.post .sources.by-chapter li{margin:0;padding:.9rem .8rem .9rem 3.25rem;position:relative;border-bottom:1px solid var(--line);line-height:1.5}
.post .sources.by-chapter li:target{background:#fff1cc;box-shadow:inset 4px 0 #a86400}
.by-chapter .number{position:absolute;left:.3rem;font-variant-numeric:tabular-nums;font-weight:700;color:var(--navy)}
.by-chapter .origin,.by-chapter .support{display:block;font-size:.94rem}
.by-chapter .support{margin-top:.28em}
.by-chapter .origin{color:#455b64}
.by-chapter .return{display:inline-block;font-size:.88rem;font-weight:600;margin-top:.35em}
.by-chapter .edition-link{display:block;font-size:.92rem;margin:.35rem 0}
.post :is(.film-text section,.by-chapter li,#story,#watch,#sources,#chapters){scroll-margin-top:6rem}
.post .ledger{border-block:2px solid #116660;margin:1.5rem 0 1.8rem;background:#eff7f4;color:var(--navy)}
.post .ledger table{border-collapse:collapse;width:100%;font-size:clamp(.87rem,2vw,1rem);line-height:1.38;font-variant-numeric:tabular-nums}
.ledger caption{text-align:left;font-size:1.08rem;font-weight:750;padding:.85rem .75rem}
.ledger th,.ledger td{padding:.64rem .75rem;border-top:1px solid #c4d7d1;text-align:right;overflow-wrap:anywhere}
.ledger thead{background:#dcece6}
.ledger th:first-child,.ledger.text-columns td,.ledger.text-columns th{text-align:left}
.ledger.text-columns th:first-child{width:32%}
.ledger thead th{overflow-wrap:normal;hyphens:auto}
.ledger th:last-child,.ledger td:last-child{min-width:5em}
.ledger tbody th{font-weight:500}
.ledger tbody tr:last-child>*{font-weight:750}
.post .sources .also{font-size:.94rem;margin:.75rem 0}
@media(max-width:500px){.ledger th,.ledger td{padding:.58rem .36rem}.post .routes{gap:.25em .9em}
.ledger thead th{font-size:.81rem;overflow-wrap:break-word}.ledger th:last-child,.ledger td:last-child{min-width:4.6em}
.post .sources.by-chapter li{padding-left:2.55rem;padding-right:.15rem}.by-chapter .number{left:0}}
</style>"""

# A work can support more than one chapter. Keep the return link pointed at the
# section that the reader was in. Without JS it goes to the first use.
RETURN_LINKS = """<script>
document.addEventListener('click',function(event){
  var ref=event.target.closest('a.ref[href^="#"]');
  if(!ref || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey)return;
  var section=ref.closest('.film-text section'),source=document.getElementById(ref.hash.slice(1));
  if(section && source){
    var back=source.querySelector('a.return');
    if(back)back.setAttribute('href','#'+section.id);
  }
});
</script>"""


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def description_digest(description):
    # A title test must not erase an article. Changes to claims, credits, chapter
    # markers or links in the description require reconciliation by the editor.
    normalized = '\n'.join(s.rstrip() for s in description.strip().splitlines())
    return sha256(normalized.encode()).hexdigest()


def source_url(url):
    if not isinstance(url, str) or not re.fullmatch(
            r'https://(?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}(?:/[^\s<>"\\]*)?', url):
        return False
    parsed = urlsplit(url)
    host = parsed.hostname
    private = {'token','access_token','auth','key','signature','x-amz-signature','api_key','apikey','password'}
    return (not host.endswith(('.local', '.internal', '.localhost', '.test', '.invalid')) and
            all(not segment.startswith('-') and not segment.endswith('-') for segment in host.split('.')) and
            not any(k.lower() in private for k,_ in parse_qsl(parsed.query,keep_blank_values=True)) and
            not re.search(r'[\x00-\x1f]',url))


def text(value):
    return (isinstance(value,str) and bool(value.strip()) and
            not re.search(r'(?i)https?://|file://|[a-z]:[\\/]|[\x00-\x1f]',value))


def source_links(description):
    """All evidence links count, including two links on one line and inline links."""
    links = set()
    for match in re.finditer(r'https?://[^\s<>"]+',description,flags=re.I):
        link = match[0].rstrip('.,;:!?')
        while link.endswith(')') and link.count(')') > link.count('('):
            link = link[:-1]
        # A verified link back to this episode isn't a research reference.
        if not link.startswith(seo.ORIGIN+'blog/'):
            links.add(link)
    return links


def read(local, video):
    require(re.fullmatch(r'[a-zA-Z0-9_-]{11}',video), 'Invalid article video ID')
    path = local('.github/episode-details/'+video+'.json')
    if not path.is_file():
        return None
    doc = json.loads(path.read_bytes())
    require(isinstance(doc,dict), 'Expected an article record for '+video)
    return doc if doc.get('format') == FORMAT else None


def validate(doc, row, chapters):
    date, video, _, _, description = row
    def check(ok, reason):
        require(ok, f'{video}: {reason}')
    check(isinstance(doc,dict) and doc.get('format') == FORMAT and doc.get('id') == video,
          'Article belongs to another film')
    check(doc.get('descriptionSHA256') == description_digest(description),
          'YouTube description changed. Check the existing article, credits and evidence.')
    duration = doc.get('duration')
    times = [offset for _,offset,_ in chapters]
    check(type(duration) is int and 0 < duration <= 28800 and len(times) >= 3
          and times[0] == 0 and all(b-a >= 10 for a,b in zip(times,times[1:]+[duration])),
          'Check chapter starts and running time')
    topics=doc.get('topics')
    check(isinstance(topics,list) and topics and all(k in seo.TOPICS for k in topics)
          and len(set(topics))==len(topics),'Unknown, repeated or missing topic')
    sources = doc.get('bibliography')
    check(isinstance(sources,list) and len(sources)>0, 'Missing bibliography')
    urls = set()
    for ref in sources:
        check(isinstance(ref,dict) and all(text(ref.get(k)) for k in ('publisher','title','locator'))
              and source_url(ref.get('url')) and isinstance(ref.get('lang','en'),str)
              and re.fullmatch(r'[a-z]{2,3}(?:-[A-Za-z]{2,8})?',ref.get('lang','en'))
              and text(ref.get('also','Optional')), 'Incomplete or unsafe source')
        check(ref['url'] not in urls, 'Duplicate source')
        urls.add(ref['url'])
        for extra in ref.get('links',[]):
            check(isinstance(extra,dict) and text(extra.get('label')) and source_url(extra.get('url'))
                  and extra['url'] not in urls, 'Invalid additional edition of a source')
            urls.add(extra['url'])
    check(source_links(description) <= urls, 'A source in the YouTube description is missing')
    editions = doc.get('editions',{})
    check(isinstance(editions,dict) and set(editions) in ({'en'}, set(seo.LANGS)),
          'Use a complete language set or a clearly labelled English article')
    coverage = None
    for lang, ed in sorted(editions.items(),key=lambda pair:pair[0]!='en'):
        check(isinstance(ed,dict) and all(text(ed.get(k)) for k in ('title','summary','credit')),
              'Missing title, summary or credit in '+lang)
        check(isinstance(ed.get('references'),list) and len(ed['references'])==len(sources)
              and all(text(n) for n in ed['references']), 'Missing source explanations in '+lang)
        check(isinstance(ed.get('chapters'),list) and len(ed['chapters'])==len(chapters)
              and all(text(c) for c in ed['chapters']), 'Incomplete chapter translation in '+lang)
        if lang=='en':
            check(ed['chapters']==[name for _,_,name in chapters], 'Chapter names differ from the film')
        sections = ed.get('sections',[])
        check(isinstance(sections,list) and len(sections)==len(chapters), 'Write a section for each chapter in '+lang)
        used, all_text, by_chapter = set(), [], []
        for section in sections:
            check(isinstance(section,list) and len(section)>=2 and all(text(t) for t in section),
                  'Missing chapter text in '+lang)
            content=' '.join(section[1:])
            check(not re.search(r'[\[\]]',section[0]+CITE.sub('',content)) and not re.search(r'\[0',content),
                  'Invalid citation marker in '+lang)
            refs = set(map(int,CITE.findall(content)))
            check(refs and min(refs)>=1 and max(refs)<=len(sources),'Missing or unknown chapter citation in '+lang)
            used.update(refs)
            by_chapter.append(refs)
            all_text.append(CITE.sub('',content).strip())
        check(used==set(range(1,len(sources)+1)),'Uncited source in '+lang)
        check(coverage is None or coverage==by_chapter,'Chapter evidence differs in '+lang)
        coverage = by_chapter
        opening = re.split(r'(?im)^\s*chapters\s*$',description)[0].strip()
        check(len(set(all_text))==len(all_text) and ' '.join(all_text).strip() not in opening
              and (lang!='en' or len(' '.join(all_text))>len(opening)),
              'Expected an original in-depth companion article, not the feed summary')
        if 'table' in ed:
            table=ed['table']
            cells=table.get('rows') if isinstance(table,dict) else None
            check(isinstance(cells,list) and len(cells)>1 and isinstance(cells[0],list)
                  and table.get('at') in times and text(table.get('caption')) and 2<=len(cells[0])<=4
                  and all(isinstance(r,list) and len(r)==len(cells[0]) and all(text(v) for v in r) for r in cells),
                  'Invalid illustration table in '+lang)
    if 'updated' in doc:
        stamp=datetime.fromisoformat(doc['updated'])
        check(stamp.tzinfo and date<=stamp<=datetime.now(timezone.utc),'Invalid article update time')


def edition(doc, lang, chapters):
    code = lang if lang in doc['editions'] else 'en'
    ed = doc['editions'][code]
    return {**ed,'article':True,'language':code, 'localized':len(doc['editions'])==len(seo.LANGS),
            'chapters':[(stamp,offset,name) for (stamp,offset,_), name in zip(chapters,ed['chapters'])],
            'bibliography':doc['bibliography'], 'duration':doc['duration'], 'topics':doc['topics'],
            'updated':doc.get('updated','')}


def plain_body(ed):
    return '\n\n'.join(CITE.sub('',p).strip() for section in ed['sections'] for p in section)


def ledger(table):
    headings,*rows=table['rows']
    header=''.join('<th scope="col">'+escape(v)+'</th>' for v in headings)
    values=''.join('<tr><th scope="row">'+escape(name)+'</th>'+''.join(
        '<td>'+escape(v)+'</td>' for v in row)+'</tr>' for name,*row in rows)
    layout='ledger text-columns' if len(headings)==2 else 'ledger'
    return ('<div class="'+layout+'"><table><caption>'+escape(table['caption'])+'</caption>'
            '<thead><tr>'+header+'</tr></thead><tbody>'+values+'</tbody></table></div>')


def reading(ed):
    lang=ed['language']
    read, all_sources, back, source, _, _ = UI[lang]
    _, watch, jump, contents, by_chapter=seo.UI[lang][:5]
    bibliography=ed['bibliography']
    labels=[('watch',watch),('chapters',jump)]
    paragraphs, groups, first = [], [], set()
    for (stamp,offset,name),(heading,*copy) in zip(ed['chapters'],ed['sections']):
        slug=f'part-{offset}'
        labels.append((slug,heading))
        cue=(f'<a class="scene-link" href="?t={offset}#watch" data-seek="{offset}">'
             f'{stamp} · {escape(name)}</a>')
        body=[]
        used=[]
        def ref(m):
            n=int(m[1])
            if n not in used:
                used.append(n)
            publisher=escape(bibliography[n-1]['publisher'])
            return f'<a class="ref" href="#source-{n}" aria-label="{source} {n}, {publisher}">[{n}]</a>'
        for i,p in enumerate(copy):
            body.append('<p>'+CITE.sub(ref,escape(p))+'</p>')
            if i==0 and ed.get('table',{}).get('at')==offset:
                body.append(ledger(ed['table']))
        paragraphs.append(f'<section id="{slug}">{cue}<h2>{escape(heading)}</h2>'+''.join(body)+'</section>')
        entries=[]
        for n in sorted(used):
            item = bibliography[n-1]
            if n in first:
                continue
            additional = ('<span class="origin" lang="en">'+escape(item['also'])+'</span>') if item.get('also') else ''
            extra_links = ''.join('<a class="edition-link" href="'+escape(link['url'])+
                                  '" rel="noopener noreferrer" lang="en">'+escape(link['label'])+'</a>'
                                  for link in item.get('links',[]))
            entries.append(f'<li id="source-{n}" value="{n}"><span class="number">[{n}]</span>'
                           f'<span class="origin">{escape(item["publisher"])} · {escape(item["locator"])}</span>'
                           f'<a href="{escape(item["url"])}" rel="noopener noreferrer" lang="{item.get("lang","en")}">'
                           f'{escape(item["title"])}</a>'
                           f'{extra_links}<span class="support">{escape(ed["references"][n-1])}</span>{additional}'
                           f'<a class="return" href="#{slug}">↑ {back}</a></li>')
        repeats=' · '.join(f'<a href="#source-{n}">[{n}] {escape(bibliography[n-1]["publisher"])}</a>'
                           for n in sorted(used) if n in first)
        first.update(used)
        groups.append(f'<h3 id="sources-{offset}">{cue}</h3>'
                      +('<ol>'+''.join(entries)+'</ol>' if entries else '')
                      +(f'<p class="also">{repeats}</p>' if repeats else ''))
    count=f'{all_sources} ({len(bibliography)})'
    labels.append(('sources',count))
    menu='<ol>'+''.join(f'<li><a href="#{key}">{escape(label)}</a></li>' for key,label in labels)+'</ol>'
    routes=(f'<p class="routes" lang="{lang}"><a href="#watch">{watch}</a>'
            f'<a href="#story">{read}</a><a href="#sources">{count}</a></p>')
    return routes, f"""<div class="wrap post-grid" lang="{lang}" data-film-article="{FORMAT}">
    <aside class="toc" aria-label="{contents}"><p class="toc-h">{contents}</p>{menu}</aside>
    <div class="post-body" id="story">
      <details class="jump-small"><summary>{contents}</summary>{menu}</details>
      <div class="prose film-text">{''.join(paragraphs)}</div>
      <p class="small reader-credit">{escape(ed['credit'])}</p>
      <section class="sources by-chapter" id="sources"><h2>{by_chapter}</h2>{''.join(groups)}
      <p><a href="#story">↑ {back}</a></p></section>
    </div>
  </div>"""
