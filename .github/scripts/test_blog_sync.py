"""End-to-end offline regressions using the real multilingual site templates."""
import json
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
        return home.refresh(data, NOW, lambda _: b'RIFF0000WEBPsample', sync_blog=True)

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
        for p in rows[:2]:
            self.assertEqual(Path('sitemap.xml').read_text('utf8').count('<loc>'+blog.SITE+p['u']+'</loc>'), 1)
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
