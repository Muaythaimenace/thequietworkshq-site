"""Offline regression tests. No requests, Git operations or writes to the checkout."""
from datetime import datetime, timezone
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import os
import tempfile

from PIL import Image
import thumbnail_sync as t

VID = 'episode0001'
NOW = datetime(2027, 10, 20, tzinfo=timezone.utc)


def feed(kind, video=VID, channel=t.home.CHANNEL, title='A full story'):
    playlist = t.TYPES[kind]+t.home.CHANNEL[2:]
    url = t.home.WATCH if kind == 'long' else 'https://www.youtube.com/shorts/'
    return f"""<feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015">
    <yt:channelId>{channel}</yt:channelId><yt:playlistId>{playlist}</yt:playlistId>
    <entry><yt:videoId>{video}</yt:videoId><yt:channelId>{channel}</yt:channelId>
    <link rel="alternate" href="{url}{video}"/><published>2027-10-01T10:00:00Z</published>
    <title>{title}</title></entry></feed>""".encode()


class ThumbnailTests(TestCase):
    def test_full_and_short_discovery(self):
        for kind, count in [('long', 4), ('short', 2)]:
            ids = t.parse_feed(feed(kind), kind, NOW)
            self.assertEqual(ids, [VID])
            row = t.register(ids[0], kind)
            self.assertEqual(len(t.variants(row)), count)
            self.assertEqual(row, t.register(VID, kind))

    def test_reject_foreign_trailer_future_and_unsafe_file(self):
        for raw in (feed('long',channel='someone-else'), feed('long',title='Channel Trailer'),
                    feed('long',video='VwMjJgLD05A'),feed('long').replace(b'2027-10', b'2029-10'),
                    b'<!DOCTYPE feed>'+feed('long')):
            with self.assertRaises(ValueError):
                t.parse_feed(raw,'long',NOW)
        with self.assertRaises(ValueError):
            t.variants(dict(t.register(VID,'long'), img='../index.html'))

    def test_same_video_replacement_changes_only_image_version(self):
        old = '0123456789abcdef'
        card = f'<div class="yt" data-yt="{VID}"><img src="img/v/featured.webp?v={old}">'
        pages = {'index.html': (card,old)}
        update = t.page_changes(pages,b'replacement')
        digest = t.sha256(b'replacement').hexdigest()[:16]
        self.assertEqual(update['index.html'],card.replace(old,digest).encode())
        self.assertEqual(t.page_changes({'index.html':(card.replace(old,digest),digest)},b'replacement'), {})

    def test_aliases_and_spotlight_have_same_owner(self):
        row = t.register(VID, 'long')
        images = t.inventory([row], {'img/v/article-name-12345678-640.webp': (VID,(640,360))}, VID)
        self.assertEqual(len(images[VID]), 6)
        self.assertIn('img/v/featured.webp', images[VID])

    def test_changed_and_repeated_content(self):
        row = t.register(VID, 'long')
        with tempfile.TemporaryDirectory() as td:
            origin = Path.cwd()
            try:
                os.chdir(td)
                Path('img/v').mkdir(parents=True)
                name = 'img/v/featured.webp'
                files = {name:(1280,720)}
                red = Image.new('RGB',(1280,720),'red')
                blue = Image.new('RGB',(1280,720),'blue')
                with patch.object(t,'source',return_value=red):
                    first = t.changes(row,files)[name]
                    Path(name).write_bytes(first)
                    self.assertEqual(t.changes(row,files),{})
                with patch.object(t,'source',return_value=blue):
                    self.assertNotEqual(first,t.changes(row,files)[name])
                with patch.object(t,'source',side_effect=OSError('no image')):
                    with self.assertRaises(OSError):
                        t.changes(row,files)
                self.assertEqual(Path(name).read_bytes(),first)
            finally:
                os.chdir(origin)

    def test_disagreement_retains_cover(self):
        images = [Image.new('RGB',(1280,720),color) for color in ('red','blue')]
        with patch.object(t,'youtube',side_effect=images), self.assertRaisesRegex(ValueError,'disagree'):
            t.source(t.register(VID,'long'))

    def test_stale_response_is_retried_and_persistent_failure_fails(self):
        with patch.object(t,'targets',return_value={'poster':b'ok'}), patch.object(t.time,'sleep'), patch('builtins.print'):
            with patch.object(t,'get',side_effect=[b'old',b'ok']) as get:
                self.assertTrue(t.verify())
                self.assertEqual(get.call_count,2)
            with patch.object(t,'get',return_value=b'old'):
                self.assertFalse(t.verify())
