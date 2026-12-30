"""Full-film companion regressions. All feeds, posters and releases are offline fixtures."""
import json
from datetime import timedelta
from html import unescape
from pathlib import Path
import re
import unittest
from unittest.mock import Mock, patch
from xml.etree import ElementTree as ET

import blog_sync as blog
import approved_articles as hold
import episode_seo as seo
import featured as home
import film_article as films
import test_blog_sync as legacy
from test_blog_sync import NOW, feed, video

ID = 'seochecks01'
DESC = ('Film summary.\n\nChapters\n00:00 The reader\n00:21 The tag\n00:44 Checking\n\n'
        'Study https://example.org/study and (https://example.org/photo?x=1&y=2).')
PARTS = seo.chapter_list(DESC,blog.CHAPTER)


def fixture(vid=ID,langs=('en',)):
    doc=dict(format=films.FORMAT,id=vid,descriptionSHA256=films.description_digest(DESC),
             duration=71,topics=['technology'],editions={},
             bibliography=[dict(title='Test <study>',publisher='A & B',locator='p. 2',url='https://example.org/study'),
                           dict(title='Test image',publisher='A & B',locator='Fig. 3',url='https://example.org/photo?x=1&y=2')])
    for lang in langs:
        doc['editions'][lang]=dict(
            title=lang+' film article',summary=lang+' searchable summary',credit='Illustrative data only.',
            chapters=[name for _,_,name in PARTS] if lang=='en' else [lang+' '+name for _,_,name in PARTS],
            references=['The reading procedure.', 'The comparison image.'],
            sections=[['First','A reading from location A. [1]'],['Second','A reading from location B. [2]'],
                      ['Third','Comparing both results & their limits. [1] [2]']],
            table=dict(at=21,caption='Two readings',rows=[['Label','Value'],['A','1'],['B','2']]))
    return doc


class SourceChecks(unittest.TestCase):
    def check_doc(self,d,desc=DESC,parts=PARTS):
        films.validate(d,(NOW,ID,'Example title','',desc),parts)

    def test_coverage_and_html_escaping(self):
        doc=fixture()
        self.check_doc(doc)
        self.assertEqual(films.description_digest(DESC),films.description_digest('\r\n'+DESC.replace('\n','  \r\n')))
        item=films.edition(doc,'en',PARTS)
        routes,html=films.reading(item)
        self.assertIn('href="#sources"',routes)
        self.assertIn('A &amp; B',html)
        self.assertIn('Test &lt;study&gt;',html)
        self.assertIn('photo?x=1&amp;y=2',html)
        self.assertEqual(html.count('id="source-1"'),1)
        self.assertEqual(html.count('id="source-2"'),1)
        self.assertEqual(html.count('class="ref"'),4)
        self.assertEqual(html.count('<h3 id="sources-'),3)
        self.assertIn('href="#source-1"', html.split('id="sources-44"')[1])
        self.assertIn('<th scope="row">B</th>',html)
        self.assertNotIn('[1]',films.plain_body(item))

    def test_search_contains_late_headings_and_source_labels_without_destinations(self):
        doc=fixture()
        doc['editions']['en']['sections'][-1][0]='Last section & end notes'
        ed=films.edition(doc,'en',PARTS)
        _,body=films.reading(ed)
        terms=blog.film_search_terms(body)
        self.assertIn('Last section & end notes',terms)
        self.assertIn('A & B',terms)
        self.assertIn('Test <study>',terms)
        self.assertIn('Test image',terms)
        self.assertNotIn('https://',terms)
        self.assertNotIn('href=',terms)
        self.assertNotIn('A reading from',terms)

    def test_topic_preview_restores_static_copy_and_escapes_it_once(self):
        page = ('<meta name="description" content="Old film">'
                '<meta property="og:description" content="Old film">'
                '<meta name="twitter:description" content="Old film">'
                '<div data-topic-summary="Original &amp; details"></div>')
        updated, desc = seo.topic_preview(page, 'technology')
        self.assertEqual(desc, 'Original & details')
        self.assertEqual(updated.count('content="Original &amp; details"'), 3)
        self.assertEqual(seo.topic_preview(updated, 'technology'), (updated, desc))
        self.assertEqual(seo.topic_preview('<p>Other copy</p>', 'technology'), ('<p>Other copy</p>', None))
        with self.assertRaisesRegex(ValueError, 'preview fields'):
            seo.topic_preview(page[page.index('<meta property='):], 'technology')

    def test_public_title_uses_the_film_id_and_the_latest_approved_feed(self):
        def searchable():
            return dict(video='film0000001', t='Companion heading', k='Chapter labels')
        cover = dict(id='film0000001', kind='long', title='First public name')
        post = searchable()
        blog.add_video_titles([post], [], [], [cover])
        self.assertEqual(post['k'], 'Chapter labels First public name')
        live = [(NOW, cover['id'], 'Film renamed & updated', '', '')]
        current = searchable()
        blog.add_video_titles([current], [post], live, [cover])
        self.assertEqual(current['k'], 'Chapter labels Film renamed & updated')
        stored = searchable()
        blog.add_video_titles([stored], [current], [], [cover])
        self.assertEqual(current, stored)
        untouched = searchable()
        blog.add_video_titles([untouched], [dict(current, video='film0000002')], [],
                              [dict(cover, kind='short')])
        self.assertEqual(untouched, searchable())
        same = searchable()
        blog.add_video_titles([same], [], [], [dict(cover, title='Companion Heading')])
        self.assertEqual(same['k'], 'Chapter labels')

    def test_english_heading_survives_upload_rename_in_other_menus(self):
        source = dict(video='film0000001', t='Original article title')
        post = dict(video=source['video'], t='Lokalisierter Titel', k='Chapter',
                    videoTitle='Current upload name')
        live = [(NOW, source['video'], post['videoTitle'], '', '')]
        blog.add_video_titles([post], [], live, [])
        original = [dict(source, video='film0000002', t='Unrelated story'), source]
        for _ in range(2):
            blog.add_primary_headlines([post], original)
        self.assertEqual(post['k'], 'Chapter Current upload name Original article title')
        self.assertEqual(post['videoTitle'], 'Current upload name')
        self.assertEqual(post['t'], 'Lokalisierter Titel')
        primary = dict(post, t='Original Article Title', k='Chapter')
        blog.add_primary_headlines([primary], [source])
        self.assertEqual(primary['k'], 'Chapter')
        blog.add_primary_headlines([primary], [])
        self.assertEqual(primary['k'], 'Chapter')

    def test_search_video_clock(self):
        for duration,expected in [('PT5M22S','5:22'),('PT2S','0:02'),('PT61M8S','1:01:08'),
                                  ('PT2H','2:00:00'),('PT0M0S',''),('invalid','')]:
            self.assertEqual(blog.video_clock({'duration':duration}),expected)
        self.assertEqual(blog.video_clock(None),'')
        self.assertEqual(blog.video_clock({}),'')

    def test_no_partial_invalid_stale_or_mismatched_editions(self):
        bad=[
            lambda d:d.update(id='notthisfilm'),
            lambda d:d.update(topics=['technology','technology']),
            lambda d:d.update(duration=49),
            lambda d:d.update(topics=['not-a-subject']),
            lambda d:d.update(descriptionSHA256='stale'),
            lambda d:d['bibliography'].pop(),
            lambda d:d['bibliography'][0].update(url='https://example.org/other'),
            lambda d:d['bibliography'].append(d['bibliography'][0]),
            lambda d:d['bibliography'][1].update(locator=''),
            lambda d:d['bibliography'][0].update(links=[{'label':'File','url':'file:///private'}]),
            lambda d:d['editions']['en']['sections'].pop(),
            lambda d:d['editions']['en']['sections'][0].__setitem__(1,'Missing credit'),
            lambda d:d['editions']['en']['sections'][0].__setitem__(1,'Unknown [3]'),
            lambda d:d['editions']['en']['sections'][0].__setitem__(1,'Broken [1] [xx]'),
            lambda d:d['editions']['en']['references'].pop(),
            lambda d:d['editions']['en']['chapters'].reverse(),
            lambda d:d['editions']['en']['table']['rows'][1].pop(),
            lambda d:d['editions']['fr']['sections'][0].__setitem__(1,'Different support [2]'),
            lambda d:d['editions'].pop('pt'),
        ]
        for i,change in enumerate(bad):
            with self.subTest(case=i):
                doc=fixture(langs=seo.LANGS)
                change(doc)
                with self.assertRaises(ValueError):
                    self.check_doc(doc)
        with self.assertRaisesRegex(ValueError,'running time'):
            self.check_doc(fixture(),parts=list(reversed(PARTS)))
        with self.assertRaisesRegex(ValueError,'description changed'):
            self.check_doc(fixture(),desc=DESC+'\nhttps://example.org/new')
        doc=fixture()
        doc['editions']['en']['sections']=[['x','A [1]'],['y','B [2]'],['z','C [2]']]
        with self.assertRaisesRegex(ValueError,'in-depth'):
            self.check_doc(doc)

    def test_link_policy_and_complete_inventory(self):
        self.assertEqual(films.source_links(DESC+'\n'+seo.ORIGIN+'blog/own-page/'),
                         {'https://example.org/study','https://example.org/photo?x=1&y=2'})
        for url in ('javascript:void(0)','http://example.org/','file:///D:/work','https://localhost/secret',
                    'https://user:pass@example.org/doc','https://paper.local/doc','https://127.0.0.1/doc',
                    'https://example.org/?access_token=private','https://example.org/path?%6Bey=secret'):
            with self.subTest(url=url):
                self.assertFalse(films.source_url(url))
        d=fixture()
        d['bibliography'][1].update(url='https://example.org/index',links=[
            dict(label='Open full text',url='https://example.org/photo?x=1&y=2')])
        self.check_doc(d)
        self.assertIn('Open full text',films.reading(films.edition(d,'en',PARTS))[1])
        with self.assertRaisesRegex(ValueError,'video ID'):
            films.read(blog.local,'../anything')


class FullFilmRelease(unittest.TestCase):
    def setUp(self):
        # The offline fixtures deliberately produce GitHub warning commands.
        # Capture those here so the release log only flags real missing films.
        messages = patch.object(home, 'print', create=True)
        self.messages = messages.start()
        self.addCleanup(messages.stop)
        old=legacy.EpisodeNotes()
        self.addCleanup(old.doCleanups)
        old.setUp()
        _,self.path,_=old.edition_fixture()
        self.homes=old.homes
        self.poster=Mock(return_value=b'RIFF0000WEBPsample')
        self.item=video(ID,'Title A',DESC)
        self.trailer=video('channel0001','Channel Trailer')
        self.payload=feed(self.item,self.trailer)
        self.put(fixture())

    def put(self,d):
        self.path.with_name(d['id']+'.json').write_text(json.dumps(d),encoding='utf8')

    def sync(self,data):
        return home.refresh(data,NOW,self.poster,sync_blog=True)

    def snapshot(self):
        return {p:p.read_bytes() for p in Path('.').rglob('*') if p.is_file() and '.github' not in p.parts}

    def test_never_print_the_description_if_no_article_is_ready(self):
        before=self.snapshot()
        for data,reason in [(feed(video('unready0001','New film',DESC),self.trailer),'Prepare the companion'),
                            (feed(video(ID,'Title',DESC+'\nNew note.'),self.trailer),'description changed')]:
            with self.assertRaisesRegex(ValueError,reason):
                self.sync(data)
            self.assertEqual(self.snapshot(),before)
        self.poster.assert_not_called()
        self.messages.assert_any_call('::warning::Missing full film articles and chapter sources: unready0001')

    def test_private_copy_enters_git_only_with_all_seven_public_article_paths(self):
        self.path.unlink()
        raw = json.dumps(fixture()).encode()
        unreleased = fixture('future00001')
        unreleased['editions']['en']['title'] = 'Private future title'
        pending = json.dumps(unreleased).encode()
        approved = hold.unpack(hold.pack([(NOW,raw),(NOW,pending)]))
        data = feed(self.item, self.trailer, video('future00001','Future',DESC,age=-1))
        changed = home.refresh(data, NOW, self.poster, sync_blog=True, approved=approved)
        self.assertNotIn('future00001', str(self.messages.call_args_list))
        self.assertNotIn('Private future title', str(self.messages.call_args_list))
        self.assertIn(self.path.as_posix(), changed)
        self.assertEqual(self.path.read_bytes(), raw)
        for path in changed:
            body=Path(path).read_bytes()
            self.assertNotIn(b'future00001',body)
            self.assertNotIn(b'Private future title',body)
        record = self.path.as_posix()
        staged = ['A\t'+p for p in changed]
        hold.check_staged({record}, staged)
        with self.assertRaisesRegex(ValueError,'matching sourced'):
            hold.check_staged({record}, [s for s in staged if not s.startswith('A\tja/blog/')])
        with self.assertRaisesRegex(ValueError,'editorial file'):
            hold.check_staged({record}, ['M\t'+record])
        self.assertEqual(home.refresh(data,NOW,self.poster,sync_blog=True,approved=approved), [])
        self.assertEqual(self.sync(data), [])

    def test_private_package_needs_a_public_film_even_after_scheduled_time(self):
        self.path.unlink()
        before = self.snapshot()
        past = NOW - timedelta(hours=3)
        ids = [ID, 'future00001', 'short000001', 'channel0001']
        approved = hold.unpack(hold.pack([(past,json.dumps(fixture(v)).encode()) for v in ids]))
        data = feed(video('future00001','Future',DESC,age=-1),self.trailer,
                    video('short000001','Short',DESC,short=True))
        self.assertEqual(home.refresh(data,NOW,self.poster,sync_blog=True,approved=approved), [])
        self.assertFalse(list(self.path.parent.glob('*.json')))
        self.assertEqual(self.snapshot(),before)
        self.poster.assert_not_called()

    def test_early_or_changed_or_mismatched_copy_never_reaches_disk(self):
        self.path.unlink()
        before = self.snapshot()
        raw = json.dumps(fixture()).encode()
        approved = hold.unpack(hold.pack([(NOW,raw)]))
        early = hold.unpack(hold.pack([(NOW+timedelta(seconds=1),raw)]))
        bad = hold.unpack(hold.pack([(NOW,raw)]))
        next(iter(bad.values()))[1] = '0'*64
        for data,package,reason in [
                (self.payload,early,'Prepare the companion'),
                (self.payload,bad,'approved copy'),
                (feed(video(ID,'Title',DESC+'\nNew note.'),self.trailer),approved,'description changed')]:
            with self.assertRaisesRegex(ValueError,reason):
                home.refresh(data,NOW,self.poster,sync_blog=True,approved=package)
            self.assertFalse(self.path.exists())
            self.assertEqual(self.snapshot(),before)
        self.poster.assert_not_called()
        with patch.object(blog,'validate',side_effect=ValueError('page check failed')):
            with self.assertRaisesRegex(ValueError,'page check failed'):
                home.refresh(self.payload,NOW,self.poster,sync_blog=True,approved=approved)
        self.assertFalse(self.path.exists())
        self.assertEqual(self.snapshot(),before)

    def test_queue_cannot_revert_a_published_correction(self):
        first = fixture()
        first['editions']['en']['title']='Earlier title'
        queue=hold.unpack(hold.pack([(NOW,json.dumps(first).encode())]))
        previous = self.path.read_bytes()
        home.refresh(self.payload,NOW,self.poster,sync_blog=True,approved=queue)
        self.assertEqual(self.path.read_bytes(),previous)
        self.assertNotIn('Earlier title',self.homes['en'].read_text('utf8'))
        self.assertEqual(self.sync(self.payload),[])

    def test_invalid_packages_do_not_echo_sensitive_input(self):
        self.assertEqual(hold.unpack(''),{})
        with self.assertRaisesRegex(ValueError,'^Invalid private article package$'):
            hold.unpack('private! untrusted content')
        raw=json.dumps(fixture()).encode()
        with self.assertRaisesRegex(ValueError,'duplicate films'):
            hold.pack([(NOW,raw),(NOW,raw)])
        with self.assertRaisesRegex(ValueError,'release times'):
            hold.pack([(NOW.replace(tzinfo=None),raw)])

    def test_shorts_trailers_and_future_uploads_cannot_create_posts_even_with_copy(self):
        self.put(fixture('future00001'))
        self.put(fixture('short000001'))
        self.put(fixture('channel0001'))
        before=self.snapshot()
        changed=self.sync(feed(video('future00001','Future',DESC,age=-1),
                               video('short000001','One minute',DESC,short=True),
                               video('channel0001','Channel Trailer',DESC)))
        self.assertFalse(changed)
        self.assertEqual(before,self.snapshot())
        self.poster.assert_not_called()

    def test_film_release_keeps_editorial_home_and_topic_descriptions(self):
        def description(path):
            page = path.read_text('utf8')
            values = [unescape(value) for value in re.findall(
                r'<meta (?:name="description"|property="og:description"|name="twitter:description") content="([^"]+)">',
                page)]
            self.assertEqual(len(values), 3, path)
            for doc in map(json.loads, blog.LD.findall(page)):
                for node in doc.get('@graph', [doc]):
                    if node.get('@type') in ('Organization', 'WebSite', 'CollectionPage'):
                        values.append(node['description'])
            self.assertEqual(len(values), 5 if path in self.homes.values() else 4, path)
            self.assertEqual(len(set(values)), 1, path)
            return values[0]

        pages = list(self.homes.values())
        topics = [p.parent/'topics/technology/index.html' for p in pages]
        before = {p: description(p) for p in pages + topics}
        self.put(fixture(langs=seo.LANGS))
        self.sync(self.payload)
        for lang, topic in zip(self.homes, topics):
            # The new story belongs in the gallery, even though its title stays out of the metadata.
            self.assertIn(lang+' film article', topic.read_text('utf8'))
        self.assertEqual({p: description(p) for p in before}, before)
        self.sync(feed(video(ID, 'Renamed film', DESC)))
        self.assertEqual({p: description(p) for p in before}, before)

    def test_title_changes_keep_addresses_and_chapter_citations(self):
        self.put(fixture(langs=seo.LANGS))
        self.assertTrue(self.sync(self.payload))
        self.assertEqual(self.sync(self.payload),[])
        addresses={}
        for lang,path in self.homes.items():
            row=json.loads((path.parent/'search-index.json').read_bytes())[0]
            self.assertEqual((row['video'],row['lang'],row['sources']),(ID,lang,2))
            self.assertEqual(row['videoTitle'], 'Title A')
            self.assertIn('Title A', row['k'])
            addresses[lang]=row['u']
            html=Path(row['u']+'index.html').read_text('utf8')
            self.assertIn('data-film-article="film-article-v1"',html)
            self.assertIn('chapter',html)
            self.assertIn('href="#source-2"',html)
            self.assertIn('data-duration="71"',html)
            self.assertEqual(html.count('rel="alternate" hreflang='),8)
            self.assertIn(films.UI[lang][0],path.read_text('utf8'))
            listing=(path.parent/'blog/index.html').read_text('utf8')
            self.assertIn(row['u']+'#sources',listing)
            self.assertIn('searchable summary',re.search(r'data-text="([^"]+)',listing)[1])
            self.assertEqual(listing.count('data-dest="'+row['id']+'"'),1)
        self.sync(feed(video(ID,'Title B',DESC)))
        for lang,path in self.homes.items():
            row=json.loads((path.parent/'search-index.json').read_bytes())[0]
            self.assertEqual(row['u'],addresses[lang])
            self.assertEqual(row['videoTitle'], 'Title B')
            self.assertIn('Title B', row['k'])
            self.assertNotIn('Title A', row['k'])
            listing=(path.parent/'blog/index.html').read_text('utf8')
            self.assertIn('title b', re.search(r'data-text="([^"]+)',listing)[1])
            self.assertNotIn('title a', re.search(r'data-text="([^"]+)',listing)[1])
        self.assertEqual(len(ET.parse('feed.xml').findall("./channel/item[title='en film article']")),1)
        before=self.snapshot()
        self.path.unlink()
        with self.assertRaisesRegex(ValueError,'Prepare the companion'):
            self.sync(self.payload)
        self.assertEqual(before,self.snapshot())

    def test_player_precedes_the_summary_and_preserves_reader_shortcuts(self):
        self.sync(self.payload)
        for lang, path in self.homes.items():
            with self.subTest(lang=lang):
                row = json.loads((path.parent/'search-index.json').read_bytes())[0]
                html = Path(row['u']+'index.html').read_text('utf8')
                page = html.split('<main id="main">', 1)[1]
                self.assertEqual(page.count('<iframe '), 1)
                self.assertEqual(page.count('class="lead answer"'), 1)
                player = page.index('<iframe ')
                self.assertLess(page.index('<h1 '), player)
                for target in ('watch', 'story', 'sources'):
                    self.assertLess(page.index('href="#'+target+'"'), player)
                self.assertLess(player, page.index('class="lead answer"'))
                self.assertLess(player, page.index('class="meta"'))
                self.assertLess(page.index('class="lead answer"'), page.index('id="story"'))
                self.assertIn('if(!watch&&(!m||(d&&t>=d)||location.hash))return;', page)
                self.assertIn('if(pending.signal.aborted)return;', page)
                self.assertIn('f.scrollIntoView({block:"center"', page)
                self.assertIn('100svh - var(--header)', html)

    def test_translations_replace_the_english_fallback_on_the_same_story(self):
        self.sync(self.payload)
        self.messages.assert_any_call('::warning::Story text is still English in the other language menus. '
                                      'Add the missing article editions for: ' + ID)
        urls = {lang: json.loads((path.parent/'search-index.json').read_bytes())[0]['u']
                for lang, path in self.homes.items()}
        self.messages.reset_mock()
        self.put(fixture(langs=seo.LANGS))
        self.sync(self.payload)
        self.assertNotIn('::warning::', str(self.messages.call_args_list))
        for lang, path in self.homes.items():
            with self.subTest(lang=lang):
                row = json.loads((path.parent/'search-index.json').read_bytes())[0]
                self.assertEqual((row['u'], row['lang']), (urls[lang], lang))
                title = lang+' film article'
                page = path.read_text('utf8')
                self.assertIn(f'<strong lang="{lang}">{title}</strong>', page)
                self.assertIn(f'>{title}</a></h2>', page)
                story = Path(row['u']+'index.html').read_text('utf8')
                self.assertIn(f'<h1 lang="{lang}">{title}</h1>', story)
                self.assertIn(f'lang="{lang}" data-film-article=', story)
                self.assertIn(f'rel="canonical" href="{blog.SITE}{urls[lang]}"', story)
        self.assertEqual(self.sync(self.payload), [])

    def test_english_only_article_has_english_canonical_and_no_false_translations(self):
        self.sync(self.payload)
        for lang,path in self.homes.items():
            row=json.loads((path.parent/'search-index.json').read_bytes())[0]
            html=Path(row['u']+'index.html').read_text('utf8')
            self.assertEqual(row['lang'],'en')
            self.assertIn('rel="canonical" href="'+blog.SITE+'blog/'+row['id']+'/"',html)
            self.assertIn('lang="en" data-film-article=',html)
            # Language links in the site navigation remain available. The
            # metadata must not advertise a translated edition of this text.
            self.assertNotIn('rel="alternate" hreflang=',html.split('</head>',1)[0])
            if lang!='en':
                self.assertIn(blog.STORY_LABEL[lang],html)

    def test_catch_up_preserves_complete_older_stories(self):
        earlier=video('backfill001','Older title',DESC,age=4)
        both=feed(earlier,self.item,self.trailer)
        self.sync(both)
        before=json.loads(Path('search-index.json').read_bytes())
        self.assertNotIn('backfill001',[item.get('video') for item in before])
        other=fixture('backfill001')
        other['editions']['en']['title']='Another film'
        self.put(other)
        self.sync(both)
        after=json.loads(Path('search-index.json').read_bytes())
        self.assertEqual([r['video'] for r in after[:2]],[ID,'backfill001'])
        self.assertEqual(before[0]['u'],after[0]['u'])
        self.assertEqual(self.sync(both),[])
        self.sync(self.payload)
        latest=json.loads(Path('search-index.json').read_bytes())
        self.assertEqual(after,latest)
        self.assertIn('Older title', latest[1]['k'])


if __name__=='__main__':
    unittest.main()
