"""Shorts remain available without scripting and match the verified catalog."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import thumbnail_sync as t
from test_thumbnail_sync import feed


NOW = datetime(2027, 11, 3, tzinfo=timezone.utc)
OLD = {**t.register('shorts00001','short'), 'title':'Older & <real>', 'published':'2027-01-01T12:30:00+00:00'}
NEW = {**t.register('shorts00002','short'), 'title':'Newer', 'published':'2027-01-02T13:30:00+00:00'}
GRID = ('<main data-gallery="videos"><section hidden data-short-list>'
        '<h2 class="sec-h">Shorts</h2><div class="clips" data-clips></div></section></main>')


class Gallery(TestCase):
    def test_all_languages_and_replay(self):
        shorts = t.short_list([OLD,NEW], NOW)
        self.assertEqual(len(t.video_pages()), 7)
        for name in t.video_pages():
            output = t.render_shorts(GRID,name,shorts)
            self.assertNotIn('hidden',output)
            self.assertIn('Older &amp; &lt;real&gt;',output)
            self.assertLess(output.index(NEW['id']),output.index(OLD['id']))
            self.assertIn('href="https://www.youtube.com/shorts/'+OLD['id']+'"',output)
            self.assertIn('src="'+'../'*name.count('/')+NEW['img']+'"',output)
            self.assertIn('270.webp 270w',output)
            self.assertEqual(output,t.render_shorts(output,name,shorts))
            self.assertEqual(GRID,t.render_shorts(output,name,[]))

    def test_eligibility(self):
        self.assertFalse(t.short_list([{**OLD,'published':'2025-01-01T00:00:00Z'},
                                      {**NEW,'published':'2028-01-01T00:00:00Z'},
                                      t.register('episode0001','long')],NOW))
        for field,value in [('img','../test.webp'),('id','invalid'),('title','')]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                t.short_list([{**NEW,field:value}],NOW)

    def test_unknown_destinations_and_duplicate_galleries(self):
        with self.assertRaises(ValueError):
            t.render_shorts(GRID,'index.html',[NEW])
        with self.assertRaises(ValueError):
            t.render_shorts(GRID+GRID,'videos/index.html',[NEW])

    def test_missing_artwork_aborts(self):
        with patch.object(t,'local',return_value=Path('missing-example-short-file')):
            with self.assertRaisesRegex(ValueError,'artwork'):
                t.gallery_updates([NEW],NOW)

    def test_refresh_known_title_even_when_poster_matches(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            old_cwd=Path.cwd()
            try:
                os.chdir(root)
                row={**OLD,'published':'2027-10-01T10:00:00+00:00'}
                Path('sitemap.xml').write_text(
                    '<urlset><url><loc>https://thequietworkshq.com/videos/</loc></url></urlset>',encoding='utf8')
                Path(t.INDEX).write_text(json.dumps([row]),encoding='utf8')
                for f in t.variants(row):
                    Path(f).parent.mkdir(parents=True,exist_ok=True)
                    Path(f).write_bytes(b'verified')
                for f in t.video_pages():
                    Path(f).parent.mkdir(parents=True,exist_ok=True)
                    Path(f).write_text(GRID,encoding='utf8')
                def read(url,**kwargs):
                    return feed('short',OLD['id'],title='Title updated') if t.TYPES['short'] in url else b''
                with patch.object(t.home,'playlist_if_started',side_effect=read), \
                     patch.object(t,'article_paths',return_value={}), \
                     patch.object(t,'homepages',return_value=(None,{'index.html':('waiting',None)})), \
                     patch.object(t,'changes',return_value={}), \
                     patch.object(t,'datetime',wraps=datetime) as clock:
                    clock.now.return_value=NOW
                    self.assertEqual(set(t.sync()[0]),{t.INDEX,'sitemap.xml',*t.video_pages()})
                    self.assertIn('<lastmod>2027-11-03</lastmod>',Path('sitemap.xml').read_text('utf8'))
                    self.assertEqual(t.load_rows()[0]['title'],'Title updated')
                    self.assertIn('Title updated',Path('ja/videos/index.html').read_text('utf8'))
                    self.assertEqual(t.sync(),([],[]))
            finally:
                os.chdir(old_cwd)
