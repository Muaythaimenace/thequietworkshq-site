"""Regression tests for the existing website search notifier. No external requests."""
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError
from io import BytesIO
import json
import indexnow as mod


def doc(route, robots="index,follow"):
    return (f'<link rel="canonical" href="{mod.SITE}{route}"><meta name="robots" content="{robots}">').encode()


def sm(*paths):
    return ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' +
            ''.join(f'<url><loc>{mod.SITE}{route}</loc></url>' for route in paths) + '</urlset>').encode()


class Notify(TestCase):
    def setUp(self):
        # Never print simulated acceptance responses in production logs.
        quiet = patch('builtins.print')
        quiet.start()
        self.addCleanup(quiet.stop)

    def test_removed_translation_consolidates_into_real_canonical(self):
        old = mod.routes(sm('', 'blog/post/', 'de/blog/post/'))
        new = mod.routes(sm('', 'blog/post/'))
        result = mod.select(old,new,set(),lambda name:doc('blog/post/'))
        self.assertEqual(result,{'de/blog/post/':doc('blog/post/')})
        self.assertFalse(mod.select(old,new,set(),lambda name:doc('other/')))

    def test_only_eligible_changes(self):
        old = mod.routes(sm('', 'blog/', 'ja/'))
        new = mod.routes(sm('', 'blog/', 'ja/', 'ja/blog/post/'))
        changed = {'blog/index.html', 'ja/search/index.html', 'search/index.html', '404.html',
                   '.github/templates/index.html', 'topics/food-and-drink/index.html'}
        pages = mod.select(old, new, changed, lambda name: doc(name.removesuffix('index.html')))
        self.assertEqual(set(pages), {'blog/', 'ja/blog/post/'})

    def test_new_exclusion_or_removal_is_reported_once(self):
        old = mod.routes(sm('', 'old/', 'retired/', 'still-live/'))
        new = mod.routes(sm(''))
        bodies = {'old/index.html': doc('old/', 'NOINDEX, follow'),
                  'still-live/index.html': doc('still-live/')}
        result = mod.select(old, new, set(), bodies.get)
        self.assertEqual(result, {'old/': bodies['old/index.html'], 'retired/': None})
        self.assertFalse(mod.select(new, new, set(bodies), bodies.get))

    def test_wrong_host_and_ambiguous_paths_are_rejected(self):
        for xml in [sm('', '../'), sm('', 'blog/', 'blog/'), sm('', 'a?q=1'), sm('missing-home/'),
                    sm('').replace(b'thequietworkshq.com', b'example.com')]:
            with self.subTest(xml=xml), self.assertRaises(ValueError):
                mod.routes(xml)

    def test_changed_sitemap_pages_must_be_indexable(self):
        for page in [None, doc('', 'NOINDEX'), doc('', 'none'), doc('other/'),
                     doc('') + b'<meta name="bingbot" content="noindex">']:
            with self.subTest(page=page), self.assertRaises(ValueError):
                mod.select({}, mod.routes(sm('')), set(), lambda name: page)

    @patch.object(mod, 'urlopen')
    def test_wait_for_real_published_response(self, load):
        r = load.return_value.__enter__.return_value
        r.status = 200
        r.geturl.return_value = mod.SITE
        r.read.return_value = b'stale'
        self.assertFalse(mod.deployed(('', b'current')))
        r.read.return_value = b'current'
        self.assertTrue(mod.deployed(('', b'current')))
        load.side_effect = HTTPError(mod.SITE, 404, 'gone', {}, BytesIO())
        self.assertTrue(mod.deployed(('', None)))
        self.assertFalse(mod.deployed(('', b'current')))

    @patch.object(mod, 'urlopen')
    def test_no_change_sends_nothing(self, load):
        mod.submit({})
        load.assert_not_called()

    @patch.object(mod.Path, 'read_text', return_value=mod.KEY)
    @patch.object(mod, 'urlopen')
    def test_response_codes_and_body(self, load, _read):
        for status in (200, 202):
            load.return_value.__enter__.return_value.status = status
            mod.submit({'blog/': b'HTML'})
            self.assertEqual(json.loads(load.call_args.args[0].data)['urlList'], [mod.SITE+'blog/'])
        load.side_effect = HTTPError(mod.ENDPOINT, 429, 'limited', {}, BytesIO())
        with self.assertRaises(HTTPError):
            mod.submit({'blog/': b'HTML'})

    @patch.object(mod, 'submit')
    @patch.object(mod, 'wait_for_pages', side_effect=RuntimeError('stale'))
    @patch.object(mod, 'changed_pages', return_value={'': b'HTML'})
    def test_dry_run_and_stale_pages(self, _changes, wait, post):
        mod.main()
        wait.assert_not_called()
        with self.assertRaises(RuntimeError):
            mod.main(send=True)
        post.assert_not_called()
