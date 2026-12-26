"""An hourly timer. A Toronto 7 a.m. slot finishes only on a verified live post."""
from datetime import datetime, time, timedelta
import json
import os
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo


def slot(now):
    # Use wall time on the release date, even when a DST change intervenes.
    day = now.date() if now.time() >= time(7, 5) else now.date() - timedelta(days=1)
    return day.isoformat()


def current(stamp, now, day):
    published = datetime.fromisoformat(stamp).astimezone(now.tzinfo)
    return (day == slot(now) and published <= now and
            (published.date().isoformat(), published.time()) >= (day, time(7)))


def confirmed(day, now, get):
    import featured as f
    import blog_sync as blog
    import film_article as films
    from thumbnail_sync import targets

    # The poster and all homepages must agree locally before any live comparison.
    expected = targets(feature_only=True)
    card = f.CARD.search(expected[''].decode())
    if not card:
        if f.WAITING in expected[''].decode():
            return False
        raise ValueError('Missing homepage feature')
    stamp = re.search(r'data-published="([^"]+)"', card[0])
    if not stamp or not current(stamp[1], now, day):
        return False
    video = re.search(r'data-yt="([\w-]{11})"', card[0])[1]
    if video in f.EXCLUDED:
        return False
    article=films.read(blog.local,video)
    if not article or not article.get('bibliography') or article.get('id')!=video:
        return False
    refs=[r['url'] for r in article['bibliography']]
    links=refs+[link['url'] for ref in article['bibliography'] for link in ref.get('links',[])]
    editions=article.get('editions',{})
    for lang in f.PAGES:
        prefix = '' if lang == 'en' else lang+'/'
        page = f.CARD.search(expected[prefix].decode())[0]
        slug = re.search(r'data-story="([a-z0-9-]+)"', page)
        if not slug:
            return False
        url = prefix+'blog/'+slug[1]+'/'
        link = ('../' if prefix else '')+url
        if f'class="feature-title"><a href="{link}">' not in page:
            return False
        for name in (url, prefix+'blog/'):
            expected[name] = blog.local(name+'index.html').read_bytes()
        if (blog.VIDEO.findall(expected[url].decode()) != [video] or
                f'data-dest="{slug[1]}"' not in expected[prefix+'blog/'].decode()):
            return False
        html=expected[url].decode()
        posts=[p for p in map(json.loads,blog.LD.findall(html)) if p.get('@type')=='BlogPosting']
        edition=editions.get(lang,editions.get('en'))
        if (len(posts)!=1 or not edition or not edition.get('sections')
                or posts[0].get('articleBody')!=films.plain_body(edition)
                or posts[0].get('headline')!=edition.get('title')
                or posts[0].get('description')!=edition.get('summary')
                or posts[0].get('citation')!=refs
                or f'data-film-article="{films.FORMAT}"' not in html
                or any(f'href="{blog.escape(ref)}"' not in html for ref in links)
                or any(blog.escape(note) not in html for note in edition.get('references',[]))
                or 'id="sources"' not in html):
            return False
        rows = json.loads(blog.local(prefix+'search-index.json').read_bytes())
        # A new film sometimes precedes thumbnail registration. Let the next
        # pass replace its temporary image before closing the slot.
        if not any(row['u'] == url and row.get('i') for row in rows):
            return False
    return all(get(blog.SITE+path) == data for path, data in expected.items())


def main():
    now = datetime.now(ZoneInfo('America/Toronto'))
    if sys.argv[1:] == ['window']:
        print(slot(now))
        return
    from thumbnail_sync import get
    day = sys.argv[1]
    if confirmed(day, now, get):
        Path('.github/.release-verified').write_text(day, encoding='ascii')
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf8') as output:
            print('verified=yes', file=output)
        print('Verified live film and article for', day)
    else:
        print('Waiting for the public full film and its complete post for', day)


if __name__ == '__main__':
    main()
