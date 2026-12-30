"""End-to-end offline regressions using the real multilingual site templates."""
import json
from hashlib import sha256
from datetime import datetime, timedelta, timezone
import os
import re
from pathlib import Path
import shutil
import tempfile
import unittest
from xml.etree import ElementTree as ET

import blog_sync as blog
import featured as home
from test_featured import feed, video as make_video


def video(*args, **kwargs):
    node = make_video(*args, **kwargs)
    date = NOW - timedelta(hours=kwargs.get('age', 1))
    node.find(home.ATOM+'published').text = date.isoformat()
    return node


NOW = datetime(2099, 1, 1, tzinfo=timezone.utc)


class EpisodeNotes(unittest.TestCase):
    def setUp(self):
        source = Path(__file__).resolve().parents[2]
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        for filename in ['feed.xml', 'sitemap.xml', 'img/og-default.jpg']:
            Path(filename).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source/filename, filename)
        Path('thumbs.json').write_text('[{"kind":"short","id":"knownshort1"}]')
        self.homes = {}
        for lang in home.PAGES:
            root = Path('') if lang == 'en' else Path(lang)
            shutil.copytree(source/root/'blog', root/'blog')
            shutil.copyfile(source/root/'search-index.json', root/'search-index.json')
            path = root/'index.html'
            self.homes[lang] = path
            html = (source/path).read_text('utf8')
            # Simulate the real failure: a homepage already showing a video with no post.
            card = home.render(html, lang, (NOW,'channel0001','Old trailer',''), 'old', slug='')
            path.write_bytes(card.encode())
        self.first = video('newstory001', 'A <test> & "more"',
                           'A description with real punctuation.\n\n0:00 Open\n0:16 Next\n\n'
                           'Source\nhttps://example.org/read?a=1&b=2\n\n</script><img src=x>', age=2)
        self.second = video('newstory002', 'A <test> & "more"', 'A different film.', age=1)
        self.raw = feed(self.first, self.second, video('channel0001','Channel Trailer'),
                        video('knownshort1','Known short'), video('ashort00001','Short',short=True),
                        video('upcoming001','Scheduled',age=-2))

    @staticmethod
    def run_feed(data):
        # Exercise the pre-article importer for reproducing older static exports.
        # The live path requires a sourced companion by default (test_film_article).
        return home.refresh(data, NOW, lambda _: b'RIFF0000WEBPsample', sync_blog=True,
                            require_articles=False)

    def test_home_archive_limits_links_and_respects_editor_changes(self):
        page = self.homes['en'].read_text('utf8')
        archive = blog.seo.home_archive
        prior = [dict(video=str(i), id='entry-'+str(i), u='blog/entry-'+str(i)+'/',
                      lang='en', c='Film', t='Item <'+str(i)+'>', i='', dt='2099-01-01') for i in range(6)]
        shown = archive(page, 'en', '1', prior)
        self.assertEqual(re.findall(r'data-dest="(entry-\d+)"', shown), ['entry-0','entry-2','entry-3'])
        self.assertIn('Item &lt;2&gt;', shown)
        self.assertEqual(shown, archive(shown, 'en', '1', prior))
        hidden = archive(shown, 'en', '0', prior[:1])
        self.assertIn('data-gallery="home" hidden', hidden)
        self.assertNotIn('data-dest="entry-', hidden)
        with self.assertRaisesRegex(ValueError, 'Unexpected content'):
            archive(hidden.replace('data-full></div>', 'data-full><p>Keep me</p></div>'), 'en', '0', prior)

    def test_catch_up_no_duplicates_and_repair(self):
        self.run_feed(self.raw)
        for lang, path in self.homes.items():
            listing = path.parent/'blog/index.html'
            search = path.parent/'search-index.json'
            rows = json.loads(search.read_bytes())
            self.assertNotEqual(rows[0]['id'], rows[1]['id'])
            self.assertIn('different film', rows[0]['k'])
            html = path.read_text('utf8')
            prefix = '' if lang == 'en' else '../'
            self.assertIn('class="feature-title"><a href="'+prefix+rows[0]['u']+'">', html)
            self.assertIn('class="btn btn-cream" href="'+home.WATCH+'newstory002"', html)
            self.assertIn('data-yt="newstory002"',html)
            archive = html.split('data-gallery="home"', 1)[1].split('</section>', 1)[0]
            self.assertFalse(archive.startswith(' hidden'))
            self.assertEqual(re.findall(r'data-dest="([^"]+)"', archive),
                             [row['id'] for row in rows if row.get('video') and row['video']!='newstory002'][:3])
            self.assertIn('href="'+prefix+rows[1]['u']+'"', archive)
            for item in rows[:2]:
                self.assertEqual(listing.read_text('utf8').count('data-dest="'+item['id']+'"'), 1)
            article = Path(rows[1]['u']+'index.html').read_text('utf8')
            self.assertIn('data-seek="16"',article)
            self.assertIn('href="https://example.org/read?a=1&amp;b=2"',article)
            self.assertNotIn('<img src=x>',article)
            self.assertIn('A &lt;test&gt; &amp; &quot;more&quot;', article)
            self.assertNotIn(blog.SHELL, article)
            self.assertEqual(blog.VIDEO.findall(article), ['newstory001'])
        self.assertEqual(self.run_feed(self.raw), [])
        self.assertEqual(len(ET.parse('feed.xml').findall("./channel/item[title='A <test> & \"more\"']")), 2)
        # These fixture videos have English notes only. The translated menus stay usable
        # without submitting duplicate copies of the prose as translations.
        locations = [n.text for n in ET.parse('sitemap.xml').findall('{*}url/{*}loc')]
        for p in rows[:2]:
            primary = blog.SITE+'blog/'+p['id']+'/'
            self.assertEqual(locations.count(primary), 1)
            for code in home.PAGES:
                prefix = '' if code == 'en' else code+'/'
                url = prefix+'blog/'+p['id']+'/'
                page = Path(url+'index.html').read_text('utf8')
                self.assertIn('rel="canonical" href="'+primary+'"', page)
                self.assertNotIn('rel="alternate" hreflang=',page)
                self.assertEqual(locations.count(blog.SITE+url), int(code == 'en'))
        search.write_text(json.dumps(rows[1:]), encoding='utf8')
        self.assertEqual(self.run_feed(self.raw), [search.as_posix()])
        # A title change keeps the same path. An older episode outliving the feed stays listed.
        self.run_feed(feed(video('newstory002', 'Updated title')))
        updated = json.loads(search.read_bytes())
        self.assertEqual(updated[0]['u'], rows[0]['u'])
        self.assertEqual(updated[0]['t'], 'Updated title')
        self.assertEqual(updated[1]['u'], rows[1]['u'])

    def test_authored_article_wins_and_missing_cover_is_safe(self):
        # Create an independently authored article in the temporary site.
        self.run_feed(self.raw)
        row = json.loads(Path('search-index.json').read_bytes())[0]
        original = Path(row['u'])/'index.html'
        before = blog.SIGN.sub('', original.read_text('utf8')).encode()
        original.write_bytes(before)
        # Move the editorial card outside the feed-owned region as on a curated page.
        listing = Path('blog/index.html')
        current = listing.read_text('utf8')
        begin = current.index('<div class="cell"',current.index('<!-- notes:start -->'))
        end = current.index('</article></div>',begin)+len('</article></div>')
        curated = current[begin:end]
        self.assertIn('data-dest="'+row['id']+'"',curated)
        listing.write_bytes((current[:begin]+current[end:]).replace('<!-- notes:end -->','<!-- notes:end -->'+curated).encode())
        vid, = blog.VIDEO.findall(before.decode())
        self.run_feed(feed(video('channel0001','Channel Trailer'),video(vid, 'A different title')))
        self.assertIn('class="feature-title"><a href="'+row['u']+'"', Path('index.html').read_text('utf8'))
        self.assertEqual(original.read_bytes(), before)

    def test_manual_edit_blocks_all_writes(self):
        self.run_feed(self.raw)
        slug = json.loads(Path('pt/search-index.json').read_bytes())[0]['u']
        path = Path(slug+'index.html')
        path.write_bytes(path.read_bytes().replace(b'A different film.', b'Human edit.'))
        before = Path('index.html').read_bytes()
        with self.assertRaisesRegex(ValueError, 'manual changes'):
            self.run_feed(feed(video('newstory003', 'Next film', age=0)))
        self.assertEqual(before, Path('index.html').read_bytes())
        self.assertNotIn('newstory003', Path('blog/index.html').read_text('utf8'))

    def test_duplicate_feed_fails_before_writing(self):
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            self.run_feed(feed(self.first,self.first))
        self.assertFalse(home.COVER.exists())

    def test_approved_article_replaces_notes_without_losing_its_url(self):
        self.run_feed(self.raw)
        rows = json.loads(Path('search-index.json').read_bytes())
        url = next(r['u'] for r in rows if 'A different film.' in r['k'])
        page = Path(url+'index.html')
        self.assertIn('id="episode-notes"', page.read_text('utf8'))
        doc = dict(id='newstory002', answer='A clear answer.', facts=['One thing.'],
                   sections=[['how', 'How?', 'Read the evidence. [1]']],
                   faq=[['Question?', 'Answer.']], credit='Test only',
                   updated='2099-01-01T00:00:00+00:00', sources=[['Study', 'https://example.org/']])
        source = Path('.github/articles/newstory002.json')
        source.parent.mkdir(parents=True)
        source.write_text(json.dumps(doc), encoding='utf8')
        self.run_feed(self.raw)
        html = page.read_text('utf8')
        self.assertIn('id="source-1"', html)
        self.assertIn('href="#how"', html)
        self.assertNotIn('id="episode-notes"', html)
        self.assertEqual(self.run_feed(self.raw), [])
        source.rename(source.with_suffix('.withdrawn'))
        with self.assertRaisesRegex(ValueError, 'Missing reviewed text'):
            self.run_feed(self.raw)
        self.assertEqual(html, page.read_text('utf8'))

    def edition_fixture(self):
        """Populate the test checkout only. Never read a remote feed or poster."""
        source = Path(__file__).resolve().parents[2]
        vid, title = 'seochecks01', 'How does a reader work?'
        description = ('A reader identifies a tag using a radio signal.\n\nA second paragraph.'
                       '\n\nChapters\n00:00 The reader\n00:21 The tag\n\nReport\nhttps://example.org/study')
        raw = feed(video(vid,title,description),video('channel0001','Channel Trailer'))
        meta = dict(id=vid,sourceSHA256=sha256((title+'\n'+description).encode()).hexdigest(),
                    duration=71,topics=['technology'],sources=[[0,'https://example.org/study']],editions={})
        for lang, path in self.homes.items():
            ed = dict(summary=lang+' summary',references=[lang+' report'],exampleTitle='Example',example='A < B')
            if lang!='en':
                ed.update(title=lang+' reader',paragraphs=[lang+' opening',lang+' detail'],chapters=['Intro','Tag'])
            meta['editions'][lang] = ed
            for folder in ('topics/technology','videos'):
                target = path.parent/folder/'index.html'
                target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(source/target,target)
        details = Path('.github/episode-details')/(vid+'.json')
        details.parent.mkdir(parents=True,exist_ok=True)
        details.write_text(json.dumps(meta),encoding='utf8')
        stem = 'img/v/youtube-'+vid+'-1234abcd-'
        Path('img/v').mkdir(exist_ok=True)
        for ext in ['640.webp','960.webp','1280.webp','1280.jpg']:
            Path(stem+ext).write_bytes(b'local fixture')
        Path('thumbs.json').write_text(json.dumps([dict(id=vid,kind='long',img=stem+'1280.jpg')]))
        return raw,details,meta

    def test_seven_localized_editions_and_static_galleries(self):
        raw, _, _ = self.edition_fixture()
        self.run_feed(raw)
        self.assertEqual(self.run_feed(raw),[])
        sitemap = {node.findtext('{*}loc'):node for node in ET.parse('sitemap.xml').getroot()}
        for lang, path in self.homes.items():
            row = json.loads((path.parent/'search-index.json').read_bytes())[0]
            self.assertEqual((row['lang'],row['video'],row['topics']),(lang,'seochecks01',['technology']))
            url = blog.SITE+row['u']
            html = Path(row['u']+'index.html').read_text('utf8')
            self.assertIn('A &lt; B',html)
            self.assertIn('content="'+lang+' summary"', html)
            self.assertIn('rel="canonical" href="'+url+'"',html)
            self.assertEqual(html.count('rel="alternate" hreflang='),8)
            self.assertEqual(html.count('property="og:locale:alternate"'),6)
            self.assertIn('loading="lazy" title=',html)
            self.assertIn('data-player-loading',html)
            self.assertLess(html.index('f.src=f.src+"&start="'),html.index('f.loading="eager"'))
            self.assertIn('1234abcd-960.webp 960w',path.read_text('utf8'))
            self.assertEqual(len(sitemap[url].findall('{*}link')),8)
            self.assertEqual(sitemap[url].findtext('{*}video/{*}duration'),'71')
            info, = [doc for doc in map(json.loads,blog.LD.findall(html)) if doc['@type']=='BlogPosting']
            self.assertEqual(info['citation'],['https://example.org/study'])
            self.assertEqual(info['inLanguage'],lang)
            for term in [*info['about'], *info['video']['hasPart']]:
                self.assertIn(term['name'], row['k'])
            self.assertNotIn('assigned',row)
            self.assertEqual(info['video']['duration'],'PT1M11S')
            clips = info['video']['hasPart']
            self.assertEqual([(x['startOffset'],x['endOffset']) for x in clips],[(0,21),(21,71)])
            for folder in ('videos','topics/technology'):
                gallery = (path.parent/folder/'index.html').read_text('utf8')
                self.assertEqual(gallery.count('data-dest="'+row['id']+'"'),1)
                self.assertNotIn('data-previews>',gallery)
                self.assertIn('<section data-long-list>',gallery)
                self.assertIn('"url": "'+url+'"',gallery)

    def test_changed_feed_retires_stale_translations_and_restores_them(self):
        raw, _, _ = self.edition_fixture()
        self.run_feed(raw)
        before = json.loads(Path('de/search-index.json').read_bytes())[0]
        changed = raw.replace(b'A second paragraph.',b'An updated paragraph.')
        self.run_feed(changed)
        self.assertEqual(self.run_feed(changed),[])
        row = json.loads(Path('de/search-index.json').read_bytes())[0]
        self.assertEqual((row['lang'],row['u']),('en',before['u']))
        body = Path(row['u']+'index.html').read_text('utf8')
        self.assertIn('An updated paragraph.',body)
        self.assertNotIn('de opening',body)
        self.assertNotIn('rel="alternate" hreflang=',body)
        self.assertNotIn('property="og:locale:alternate"',body)
        self.assertIn('property="og:locale" content="en_US"',body)
        self.assertIn('rel="canonical" href="'+blog.SITE+row['u'][3:]+'"',body)
        locs = [n.text for n in ET.parse('sitemap.xml').findall('{*}url/{*}loc') if row['id'] in n.text]
        self.assertEqual(locs,[blog.SITE+row['u'][3:]])
        self.run_feed(raw)
        self.assertEqual(json.loads(Path('de/search-index.json').read_bytes())[0],before)
        self.assertEqual(self.run_feed(raw),[])

    def test_incomplete_metadata_blocks_partial_release(self):
        raw, details, meta = self.edition_fixture()
        before = {p:p.read_bytes() for p in Path('.').rglob('*.html')}
        for key, bad in (('duration',21),('sources',[[4,'https://example.org/study']]),
                         ('sources',[[0,'https://example.org/different']]),('topics',['nonexistent'])):
            details.write_text(json.dumps({**meta,key:bad}),encoding='utf8')
            with self.assertRaises(ValueError):
                self.run_feed(raw)
        meta['editions']['ja']['chapters'].pop()
        details.write_text(json.dumps(meta),encoding='utf8')
        with self.assertRaisesRegex(ValueError,'Incomplete translation'):
            self.run_feed(raw)
        self.assertEqual({p:p.read_bytes() for p in Path('.').rglob('*.html')},before)

    def test_delayed_poster_reaches_search_articles_sitemap_and_galleries(self):
        raw, _, _ = self.edition_fixture()
        registered = Path('thumbs.json').read_bytes()
        Path('thumbs.json').write_bytes(b'[]')
        self.run_feed(raw)
        for lang, home_page in self.homes.items():
            record = json.loads((home_page.parent/'search-index.json').read_bytes())[0]
            self.assertFalse(record['i'])
            for folder in ('videos','topics/technology','blog'):
                page = (home_page.parent/folder/'index.html').read_text('utf8')
                card = re.search(r'data-dest="'+re.escape(record['id'])+r'">\s*<div class="thumb"><img [^>]+>',page)
                self.assertIsNotNone(card, (lang,folder))
                self.assertIn('img/og-default.jpg" width="1200" height="630"',card[0])
        self.assertNotIn('1234abcd',Path('sitemap.xml').read_text('utf8'))
        Path('thumbs.json').write_bytes(registered)
        self.assertTrue(self.run_feed(raw))
        sitemap = {node.findtext('{*}loc'):node for node in ET.parse('sitemap.xml').getroot()}
        for lang, home_page in self.homes.items():
            record = json.loads((home_page.parent/'search-index.json').read_bytes())[0]
            self.assertIn('1234abcd',record['i'])
            self.assertIn('"VideoObject"',Path(record['u']+'index.html').read_text('utf8'))
            node = sitemap[blog.SITE+record['u']]
            poster = node.findtext('{*}image/{*}loc')
            self.assertEqual(poster,blog.SITE+'img/v/youtube-seochecks01-1234abcd-1280.jpg')
            self.assertEqual(poster,node.findtext('{*}video/{*}thumbnail_loc'))
            for folder in ('videos','topics/technology','blog'):
                page = (home_page.parent/folder/'index.html').read_text('utf8')
                self.assertIn('1234abcd-640.webp" width="640" height="360"',page)
        self.assertEqual(self.run_feed(raw),[])

    def test_only_changed_sitemap_pages_get_new_dates(self):
        raw, _, _ = self.edition_fixture()
        def dates():
            return {n.findtext('{*}loc'):n.findtext('{*}lastmod') for n in ET.parse('sitemap.xml').getroot()}
        unaffected = blog.SITE+'topics/science/'
        old = dates()[unaffected]
        self.run_feed(raw)
        after = dates()
        self.assertEqual(after[unaffected],old)
        for lang, path in self.homes.items():
            prefix = '' if lang == 'en' else lang+'/'
            for route in ['', 'videos/', 'topics/technology/', 'blog/']:
                self.assertEqual(after[blog.SITE+prefix+route],NOW.date().isoformat())
        self.assertEqual(home.refresh(raw,NOW+timedelta(days=1),lambda _:self.fail('download'),sync_blog=True,require_articles=False),[])
        self.assertEqual(dates(),after)

    def topic_fixture(self):
        raw, details, meta = self.edition_fixture()
        meta['topics'] = ['history']
        details.write_text(json.dumps(meta),encoding='utf8')
        source = Path(__file__).resolve().parents[2]
        pages = [path.parent/'topics/history/index.html' for path in self.homes.values()]
        for page in pages:
            page.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(source/page,page)
        # Only the synthetic film should qualify History here. The temporary
        # site also contains published stories, which can qualify on their own.
        for home_page in self.homes.values():
            for story in (home_page.parent/'blog').glob('*/index.html'):
                story.rename(story.with_suffix('.fixture'))
        xml = Path('sitemap.xml').read_text('utf8')
        xml = re.sub(r'<url><loc>[^<]*/topics/history/</loc>.*?</url>\s*','',xml,flags=re.S)
        Path('sitemap.xml').write_bytes(xml.encode())
        return raw,pages

    def test_secondary_topic_is_indexable_only_with_complete_sourced_editions(self):
        raw,pages = self.topic_fixture()
        links = {blog.SITE+page.parent.as_posix()+'/' for page in pages}
        def sitemap():
            return {node.findtext('{*}loc'):node for node in ET.parse('sitemap.xml').getroot()}
        self.run_feed(raw)
        for page in pages:
            html = page.read_text('utf8')
            self.assertIn('<meta name="robots" content="index,follow,',html)
            self.assertEqual(html.count('rel="alternate" hreflang='),8)
            self.assertEqual(html.count('property="og:locale:alternate"'),6)
            self.assertIn('data-dest=',html)
            node = sitemap()[blog.SITE+page.parent.as_posix()+'/']
            self.assertEqual({link.get('href') for link in node.findall('{*}link')},links)
            self.assertEqual(node.findtext('{*}lastmod'),NOW.date().isoformat())
        self.assertEqual(self.run_feed(raw),[])
        # A feed change invalidates the translations. A keyword match on its own is insufficient.
        stale = raw.replace(b'A second paragraph.',b'The history of this reader.')
        self.run_feed(stale)
        self.assertFalse(links.intersection(sitemap()))
        for page in pages:
            html = page.read_text('utf8')
            self.assertIn('content="noindex,follow"',html)
            self.assertNotIn('rel="alternate" hreflang=',html)
            self.assertNotIn('property="og:locale:alternate"',html)
        self.assertEqual(self.run_feed(stale),[])
        self.run_feed(raw)
        self.assertTrue(links.issubset(sitemap()))
        self.assertEqual(self.run_feed(raw),[])

    def test_partial_topic_set_cannot_publish(self):
        raw,pages = self.topic_fixture()
        before = Path('sitemap.xml').read_bytes()
        pages[-1].unlink()
        with self.assertRaisesRegex(ValueError,'Incomplete managed topic'):
            self.run_feed(raw)
        self.assertEqual(before,Path('sitemap.xml').read_bytes())

    def test_secondary_topic_respects_manual_sitemap_entries(self):
        raw,pages = self.topic_fixture()
        old = Path('sitemap.xml').read_text('utf8')
        manual = '<url><loc>'+blog.SITE+'topics/history/</loc></url>\n'
        before = old.replace('</urlset>',manual+'</urlset>').encode()
        Path('sitemap.xml').write_bytes(before)
        with self.assertRaisesRegex(ValueError,'Independently maintained topic'):
            self.run_feed(raw)
        self.assertEqual(before,Path('sitemap.xml').read_bytes())

    def test_no_video_sitemap_for_generic_poster(self):
        raw, _, _ = self.edition_fixture()
        Path('thumbs.json').write_text('[]')
        self.run_feed(raw)
        row = json.loads(Path('search-index.json').read_bytes())[0]
        story = Path(row['u']+'index.html').read_text('utf8')
        self.assertNotIn('"VideoObject"',story)
        self.assertNotIn('1234abcd-960.webp',Path('index.html').read_text('utf8'))
        matching = [u for u in ET.parse('sitemap.xml').getroot() if row['id'] in u.findtext('{*}loc')]
        self.assertEqual(len(matching),7)
        self.assertTrue(all(n.find('{*}video') is None for n in matching))

    def test_all_article_menus_match_their_sections(self):
        root = Path(__file__).resolve().parents[2]
        for entry in (root/'.github/articles').glob('*.json'):
            doc = json.loads(entry.read_bytes())
            self.assertEqual(entry.stem, doc['id'])
            for lang in home.PAGES:
                folder = root if lang == 'en' else root/lang
                matches = [p.read_text('utf8') for p in (folder/'blog').glob('*/index.html')
                           if blog.VIDEO.findall(p.read_text('utf8')) == [doc['id']]]
                self.assertEqual(len(matches), 1)
                html = matches[0]
                desktop = html.split('<aside class="toc"',1)[1].split('</aside>',1)[0]
                mobile = html.split('<details class="jump-small"',1)[1].split('</details>',1)[0]
                self.assertEqual(re.findall('href="#([^"]+)"', desktop),
                                 re.findall('href="#([^"]+)"', mobile))
                for section in doc['sections']:
                    self.assertIn('href="#'+section[0]+'"',desktop)
                for anchor in re.findall('href="#([^"]+)"', desktop):
                    self.assertEqual(html.count('id="'+anchor+'"'),1)
                self.assertIn('id="faq"',html)
                self.assertIn('id="sources"',html)
                self.assertIn('id="in-short"',html)


if __name__ == '__main__':
    unittest.main()
