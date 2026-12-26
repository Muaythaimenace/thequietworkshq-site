"""Website outage regressions. No live requests or repository mutations."""
from datetime import datetime, timezone
from contextlib import redirect_stdout
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, MagicMock
from urllib.error import HTTPError

import featured as home
import thumbnail_sync as thumbs
import sync_health as health
from test_thumbnail_sync import feed


class IncidentTests(unittest.TestCase):
    def test_opening_feed_only_does_not_clear_a_cover_incident(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            state = root/'clock'
            previous = {'active': {'poster': [1, 1], 'long': [1, 1]}, 'alerted': False}
            state.write_text(json.dumps(previous))
            old = Path.cwd()
            os.chdir(root)
            try:
                with patch.dict(os.environ, SYNC_KIND='feature', SYNC_OBSERVED='{"long":true}',
                                GITHUB_OUTPUT=str(root/'out'), GITHUB_STEP_SUMMARY=str(root/'summary')), \
                        patch.object(health, 'STATE', state), redirect_stdout(StringIO()):
                    Path('index.html').write_text(home.WAITING, encoding='utf8')
                    health.main()
                    self.assertEqual(json.loads(state.read_text())['active'], {'poster': [1, 1]})
                    Path('index.html').write_text('<main>Published</main>', encoding='utf8')
                    with self.assertRaisesRegex(ValueError, 'invalid website sync result'):
                        health.main()
            finally:
                os.chdir(old)

    def test_requires_count_and_elapsed_time(self):
        state, alert = health.update({}, {'long': False}, 100)
        self.assertFalse(alert)
        self.assertFalse(health.update(state, {'long': False}, 4000)[1])
        state, _ = health.update(state, {'long': False}, 200)
        state, alert = health.update(state, {'long': False}, 3699)
        self.assertFalse(alert)
        state, alert = health.update(state, {'long': False}, 3700)
        self.assertTrue(alert)
        self.assertFalse(health.update(state, {'long': False}, 40000)[1])

    def test_partial_recovery_merges_both_jobs_but_new_outage_rearms(self):
        state = {}
        both = {'long': False, 'short': False, 'covers': True}
        for ts in [100, 500, 3700]:
            state, alert = health.update(state, both, ts)
        self.assertTrue(alert)
        state, alert = health.update(state, {'long': True, 'poster': True}, 4000)
        self.assertEqual(set(state['active']), {'short'})
        self.assertFalse(alert)
        state, alert = health.update(state, {**both, 'long': True}, 7700)
        self.assertFalse(alert)
        state, alert = health.update(state, {**both, 'long': True, 'short': True}, 7800)
        self.assertEqual((state, alert), ({}, False))
        for ts in [8000, 9000, 11600]:
            state, alert = health.update(state, {'long': False}, ts)
        self.assertTrue(alert)

    def test_recovery_before_threshold_and_alternating_failures(self):
        state, _ = health.update({}, {'long': False}, 100)
        state, _ = health.update(state, {'long': True, 'short': False}, 3700)
        self.assertEqual(state['active'], {'short': [3700, 1]})
        self.assertEqual(health.update(state, {'short': True}, 3900), ({}, False))

    def test_real_step_outputs_restore_and_clear(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            out = folder/'out'
            state = folder/'clock'
            def run(ts, kind, values):
                out.write_text('')
                with patch.dict(os.environ, GITHUB_OUTPUT=str(out), SYNC_KIND=kind,
                                SYNC_OBSERVED=json.dumps(values), GITHUB_STEP_SUMMARY=str(folder/'summary')), \
                        patch.object(health, 'STATE', state), patch.object(health.time, 'time', return_value=ts), \
                        redirect_stdout(StringIO()):
                    health.main()
                return out.read_text().splitlines()
            self.assertEqual(run(5, 'feature', {'long': True, 'poster': True}), [])
            self.assertFalse(state.exists())
            events = [{'long': False}, {'long': False, 'short': True, 'covers': True}]
            for i in range(18):
                result = run(100 + 300*i, ['feature', 'thumbnails'][i % 2], events[i % 2])
                self.assertEqual('notify=yes' in result, i == 12)
                if i == 12:
                    self.assertIn('changed=yes', result)
            self.assertEqual(run(5900, 'feature', {'long': True, 'poster': True}), ['changed=yes'])
            self.assertEqual(json.loads(state.read_text()), {})
            with self.assertRaises(ValueError):
                run(6000, 'thumbnails', {'long': True})

    def test_invalid_cache_cannot_suppress_alerts(self):
        for state in [{'active': {'other': [10, 1]}}, {'alerted': 2},
                      {'active': {'short': [99999, 2]}}]:
            with self.assertRaises(ValueError):
                health.update(state, {'long': False}, 1000)


class PlaylistTests(unittest.TestCase):
    def err(self, code=503, url=home.FEED):
        return HTTPError(url, code, 'unavailable', {}, BytesIO())

    @patch.object(health.time, 'sleep')
    @patch.object(health, 'build_opener')
    def test_defer_only_transport_outages(self, build, sleep):
        fetch = build.return_value.open
        fetch.side_effect = [self.err(), TimeoutError(), self.err(502)]
        self.assertIsNone(health.playlist(home.FEED))
        self.assertEqual(fetch.call_count, 3)
        self.assertEqual(sleep.call_count, 2)
        for exc in (self.err(403), self.err(404), self.err(503, 'https://example.org/')):
            fetch.side_effect = [self.err(), exc]
            with self.assertRaises(HTTPError):
                health.playlist(home.FEED)

    @patch.object(health.time, 'sleep')
    @patch.object(health, 'build_opener')
    def test_retry_recovers_and_validates_feed(self, build, sleep):
        response = MagicMock()
        response.__enter__.return_value = response
        response.status, response.url = 200, home.FEED
        response.read.return_value = feed('long')
        build.return_value.open.side_effect = [self.err(), response]
        raw = health.playlist(home.FEED)
        self.assertEqual(thumbs.parse_feed(raw, 'long', datetime(2027, 12, 19, tzinfo=timezone.utc)), ['episode0001'])
        response.read.return_value = b''
        build.return_value.open.side_effect = [response]
        with self.assertRaises(ValueError):
            health.playlist(home.FEED)

    @patch.object(health, 'playlist', return_value=None)
    @patch.object(health, 'observe')
    @patch.object(home, 'refresh')
    def test_outage_does_not_modify_site_and_bad_digest_fails(self, refresh, observe, playlist):
        with patch.object(thumbs, 'targets') as targets, redirect_stdout(StringIO()):
            self.assertEqual(home.main(), 3)
            targets.assert_called_once_with(feature_only=True)
            observe.assert_called_once_with({'long': False})
            targets.side_effect = ValueError('Stale poster')
            with self.assertRaisesRegex(ValueError, 'Stale poster'):
                home.main()
        refresh.assert_not_called()

    @patch.object(health, 'playlist', return_value=feed('long'))
    @patch.object(health, 'observe')
    def test_refresh_after_recovery_and_hard_errors(self, observe, playlist):
        with patch.object(home, 'refresh') as refresh, redirect_stdout(StringIO()):
            self.assertEqual(home.main(), 0)
            observe.assert_called_once_with({'long': True, 'poster': True})
            refresh.side_effect = ValueError('Bad homepage')
            with self.assertRaises(ValueError):
                home.main()
            refresh.side_effect = home.PosterUnavailable()
            with patch.object(thumbs, 'targets'):
                self.assertEqual(home.main(), 3)
                observe.assert_called_with({'long': True, 'poster': False})

    @patch.object(thumbs, 'load_rows', return_value=[thumbs.register('episode0001', 'long')])
    @patch.object(thumbs, 'article_paths', return_value={})
    @patch.object(thumbs, 'homepages', return_value=('episode0001', {}))
    @patch.object(health, 'playlist')
    def test_thumbnail_retention_and_foreign_feed(self, playlist, *_):
        playlist.side_effect = [None, None]
        with redirect_stdout(StringIO()), patch.object(thumbs, 'changes', return_value={}), \
                patch.object(Path, 'read_bytes', return_value=b'poster'), \
                patch.object(Path, 'write_bytes') as write:
            self.assertEqual(thumbs.sync(), ([], ['long feed', 'short feed']))
            write.assert_not_called()
        playlist.side_effect = [feed('long', channel='other')]
        with self.assertRaisesRegex(ValueError, 'Unexpected YouTube playlist'):
            thumbs.sync()


if __name__ == '__main__':
    unittest.main()
