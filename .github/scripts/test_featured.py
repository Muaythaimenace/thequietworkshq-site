"""Run with python -B .github/scripts/test_featured.py. No network required."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import os
import tempfile
import unittest
from xml.etree import ElementTree as ET
from io import BytesIO
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

import featured as f

NOW = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)
EPISODE = 'episode0001'
TRAILER = 'channel0001'
CREDIT = 'This trailer uses AI-generated narration.'


def video(vid, title, description='', age=1, short=False):
    node = ET.Element(f.ATOM + 'entry')
    ET.SubElement(node, f.YT + 'channelId').text = f.CHANNEL
    ET.SubElement(node, f.YT + 'videoId').text = vid
    ET.SubElement(node, f.ATOM + 'title').text = title
    ET.SubElement(node, f.ATOM + 'published').text = (NOW - timedelta(hours=age)).isoformat()
    base = 'https://www.youtube.com/shorts/' if short else f.WATCH
    ET.SubElement(node, f.ATOM + 'link', rel='alternate', href=base + vid)
    group = ET.SubElement(node, f.MEDIA + 'group')
    ET.SubElement(group, f.MEDIA + 'description').text = description
    return node


def feed(*entries):
    root = ET.Element(f.ATOM + 'feed')
    ET.SubElement(root, f.YT + 'channelId').text = f.CHANNEL
    ET.SubElement(root, f.YT + 'playlistId').text = f.PLAYLIST
    root.extend(entries)
    return ET.tostring(root)


class FeedOutage(unittest.TestCase):
    def setUp(self):
        self.urlopen = self._patch(f, 'urlopen')
        self._patch(f.time, 'sleep')
        env = patch.dict(os.environ, GITHUB_EVENT_NAME='workflow_dispatch')
        env.start()
        self.addCleanup(env.stop)

    def _patch(self, obj, name):
        patcher = patch.object(obj, name)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def errors(self, *codes, url=f.FEED):
        self.urlopen.side_effect = [HTTPError(url, code, 'Unavailable', {}, BytesIO()) for code in codes]

    def test_defer_only_with_matching_saved_feature(self):
        with tempfile.TemporaryDirectory() as folder:
            original = Path.cwd()
            try:
                os.chdir(folder)
                f.COVER.parent.mkdir(parents=True)
                poster = b'RIFF0000WEBPtest'
                f.COVER.write_bytes(poster)
                digest = f.sha256(poster).hexdigest()[:16]
                for lang in f.PAGES:
                    path = Path('index.html') if lang == 'en' else Path(lang)/'index.html'
                    path.parent.mkdir(exist_ok=True)
                    path.write_text(f'<div class="yt" data-yt="{EPISODE}">'
                                    f'<img src="img/v/featured.webp?v={digest}"></div>', encoding='utf8')

                self.errors(503, 503, 503)
                with patch.object(f, 'refresh') as refresh, patch('builtins.print') as log:
                    self.assertEqual(f.main(), 3)
                    self.assertEqual(self.urlopen.call_count, 3)
                    refresh.assert_not_called()
                    self.assertIn('::warning::', log.call_args.args[0])

                f.COVER.write_bytes(b'changed')
                self.errors(503, 503, 503)
                with self.assertRaisesRegex(ValueError, 'Stale local'):
                    f.main()
                f.COVER.write_bytes(poster)
                page = Path('de/index.html')
                page.write_text(page.read_text('utf8').replace(EPISODE, 'episode0002'), encoding='utf8')
                self.errors(503, 503, 503)
                with self.assertRaisesRegex(ValueError, 'identities disagree'):
                    f.main()
            finally:
                os.chdir(original)

    def test_non_dispatch_events_and_other_errors_still_fail(self):
        for event in ('schedule', 'push', ''):
            with self.subTest(event=event), patch.dict(os.environ, GITHUB_EVENT_NAME=event):
                self.errors(503, 503, 503)
                with self.assertRaises(HTTPError):
                    f.main()
        for codes in [(403, 503, 503), (503, 500, 503), (503, 503, 404)]:
            with self.subTest(codes=codes), self.assertRaises(HTTPError):
                self.errors(*codes)
                f.main()
        self.errors(503, 503, 503, url='https://example.org/redirect')
        with self.assertRaises(HTTPError):
            f.main()

    def test_recovery_keeps_refresh_and_cover_failures_visible(self):
        response = MagicMock()
        response.__enter__.return_value = response
        response.url, response.status = f.FEED, 200
        response.read.return_value = b'feed'
        self.urlopen.side_effect = [HTTPError(f.FEED, 503, 'Unavailable', {}, BytesIO()), response]
        with patch.object(f, 'refresh') as refresh:
            self.assertEqual(f.main(), 0)
            self.assertEqual(refresh.call_args.args[0], b'feed')

        self.urlopen.side_effect = [response]
        with patch.object(f, 'refresh', side_effect=HTTPError('cover', 503, '', {}, BytesIO())):
            with self.assertRaises(HTTPError):
                f.main()


class HomepageSelection(unittest.TestCase):
    def setUp(self):
        self.full = video(EPISODE, 'How do bridges work?', age=48)
        self.trailer = video(TRAILER, 'What If You Could See the Answer?',
                             'First paragraph.\n\nChannel link.\n\n' + CREDIT)

    def test_unrelated_title_with_disclosure_at_end(self):
        self.assertEqual(f.select(feed(self.trailer, self.full), NOW, set())[1], EPISODE)

    def test_replacements_and_legacy_trailers(self):
        replacements = [
            video('channel0002', 'The Quiet Works | Official Channel Trailer'),
            video('channel0003', 'Channel Trailer — Welcome'),
            video('channel0004', 'Welcome', 'Hello\n#ChannelTrailer'),
            video('channel0005', 'Welcome', 'CHANNEL TRAILER\n\nMore copy'),
            video('channel0006', 'New intro', 'This channel trailer uses AI‑generated narration.'),
            video('channel0007', 'Welcome', 'Intro. ' + CREDIT),
            *(video(vid, 'Unmarked old intro') for vid in f.EXCLUDED),
        ]
        for clip in replacements:
            with self.subTest(clip.findtext(f.ATOM + 'title')):
                self.assertEqual(f.select(feed(self.full, clip), NOW, set())[1], EPISODE)

    def test_real_episodes_stay_eligible(self):
        for title, desc in [
            ('Why does a trailer sway?', 'This video uses AI-generated narration.'),
            ('What makes a channel trailer work?', 'Watch our channel trailer below.'),
            ('How do movie trailers work?', 'This trailer uses air brakes.'),
            ('A minute of science', 'What If You Could See the Answer?'),
        ]:
            with self.subTest(title):
                newest = video('episode0002', title, desc, age=2)
                self.assertEqual(f.select(feed(self.trailer, newest, self.full), NOW, set())[1],
                                 'episode0002')

    def test_shorts_future_and_foreign_feed(self):
        data = feed(self.full, video('short000001', 'Short', short=True),
                    video('short000002', 'Hashtag #Shorts'), video('short000003', 'Known short'),
                    video('episode0002', 'Not yet public', age=-1))
        self.assertEqual(f.select(data, NOW, {'short000003'})[1], EPISODE)
        with self.assertRaises(ValueError):
            f.select(data.replace(f.CHANNEL.encode(), b'another-channel'), NOW, set())

    def test_recovery_only_when_old_feature_is_a_trailer(self):
        data = feed(self.trailer, self.full)
        for vid in [TRAILER, *f.EXCLUDED]:
            item = f.select(data, NOW, set(), previous=(vid, NOW - timedelta(hours=1)))
            self.assertEqual(item[1], EPISODE)
        with self.assertRaisesRegex(ValueError, 'older'):
            f.select(data, NOW, set(), previous=('episode0002', NOW))
        with self.assertRaisesRegex(ValueError, 'older'):
            f.select(feed(self.full), NOW, set(), previous=(TRAILER, NOW))
        with self.assertRaisesRegex(ValueError, 'No eligible'):
            f.select(feed(self.trailer), NOW, set())

    def test_all_languages_and_refresh_safety(self):
        # The test only writes to a temporary copy. Use real homepage markup.
        root = Path(__file__).resolve().parents[2]
        paths = [Path('index.html') if lang == 'en' else Path(lang) / 'index.html'
                 for lang in f.PAGES]
        cover = b'RIFF0000WEBPtest'
        with tempfile.TemporaryDirectory() as folder, patch.object(f, 'story', return_value=''):
            original = Path.cwd()
            try:
                os.chdir(folder)
                Path('thumbs.json').write_text('[]', encoding='utf8')
                for lang, dest in zip(f.PAGES, paths):
                    template = (root / dest).read_text(encoding='utf8')
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    previous = (NOW - timedelta(hours=1), TRAILER, 'Earlier feature', '')
                    dest.write_text(f.render(template, lang, previous, 'old'), encoding='utf8')
                data = feed(self.trailer, self.full)
                with self.assertRaises(OSError):
                    f.refresh(data, NOW, self._failed_cover)
                for dest in paths:
                    self.assertIn(TRAILER, dest.read_text(encoding='utf8'))
                requested = []

                def image(vid):
                    requested.append(vid)
                    return cover

                self.assertEqual(len(f.refresh(data, NOW, image)), len(paths) + 1)
                self.assertEqual(f.refresh(data, NOW, image), [])
                self.assertEqual(requested, [EPISODE])
                self.assertEqual(f.COVER.read_bytes(), cover)
                for dest in paths:
                    card = f.CARD.search(dest.read_text(encoding='utf8'))[0]
                    self.assertIn('data-yt="' + EPISODE + '"', card)
                    self.assertNotIn(TRAILER, card)
                    self.assertIn(f.WATCH + EPISODE, card)
            finally:
                os.chdir(original)

    @staticmethod
    def _failed_cover(vid):
        raise OSError('Unavailable cover')


if __name__ == '__main__':
    unittest.main()
