"""Offline tests, including overnight carry and the two Canadian UTC offsets."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import os
import unittest
from unittest.mock import Mock, patch

import release_check as check


class ReleaseClock(unittest.TestCase):
    def test_rollover_and_dst(self):
        for offset in (-5, -4):
            tz = timezone(timedelta(hours=offset))
            for hour, minute, day in [(0,5,18),(6,5,18),(7,4,18),(7,5,19),(12,5,19),(23,5,19)]:
                now = datetime(2026, 12, 19, hour, minute, tzinfo=tz)
                self.assertEqual(check.slot(now), '2026-12-'+str(day))
            now = datetime(2026, 12, 19, 7, 5, tzinfo=tz)
            public = now.astimezone(timezone.utc) - timedelta(minutes=5)
            self.assertTrue(check.current(public.isoformat(), now, check.slot(now)))
            self.assertFalse(check.current((public-timedelta(seconds=1)).isoformat(), now, check.slot(now)))
            self.assertFalse(check.current((public+timedelta(hours=1)).isoformat(), now, check.slot(now)))
            self.assertFalse(check.current(public.isoformat(), now, '2026-12-18'))

    def test_late_film_after_midnight(self):
        now = datetime.fromisoformat('2026-12-20T03:05:00-05:00')
        self.assertTrue(check.current('2026-12-20T06:30:00+00:00', now, '2026-12-19'))
        self.assertFalse(check.current('2026-12-18T17:00:00+00:00', now, '2026-12-19'))

    def test_public_verification(self):
        import thumbnail_sync as thumb
        import blog_sync
        import featured
        root = Path(__file__).resolve().parents[2]
        old = Path.cwd()
        self.addCleanup(os.chdir, old)
        os.chdir(root)
        # Do not depend on which episode is currently featured or on today's date.
        import re
        pages = thumb.targets(feature_only=True)
        if featured.WAITING in pages[''].decode():
            get = Mock()
            self.assertFalse(check.confirmed('2026-12-26',datetime.fromisoformat('2026-12-26T07:05:00-05:00'),get))
            get.assert_not_called()
            return
        card = featured.CARD.search(pages[''].decode())[0]
        stamp = re.search('data-published="([^"]+)"',card)[1]
        fake = datetime.fromisoformat('2026-12-19T12:05:00-05:00')
        def live(url):
            path = url.removeprefix(blog_sync.SITE)
            if path in pages:
                return pages[path]
            return Path(path+'index.html').read_bytes()
        with patch.object(check, 'current', return_value=False):
            get = Mock()
            self.assertFalse(check.confirmed('2026-12-19',fake,get))
            get.assert_not_called()
        with patch.object(check, 'current', return_value=True) as current:
            self.assertFalse(check.confirmed('2026-12-19',fake,lambda url:b'old response'))
            current.assert_called_with(stamp, fake, '2026-12-19')
            rows = {l:Path(('' if l=='en' else l+'/')+'search-index.json') for l in featured.PAGES}
            import json
            ready = all(any(i.get('i') and 'data-story="'+i['id']+'"' in card
                            for i in json.loads(p.read_bytes())) for p in rows.values())
            self.assertEqual(check.confirmed('2026-12-19',fake,live),ready)
            def missing(url):
                return b'not published' if '/blog/' in url else live(url)
            self.assertFalse(check.confirmed('2026-12-19',fake,missing))


if __name__ == '__main__':
    unittest.main()
