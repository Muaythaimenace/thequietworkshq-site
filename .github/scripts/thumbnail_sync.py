"""Keep the existing website image sizes in sync with public YouTube artwork."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import sys
import time
from urllib.request import Request, build_opener, HTTPRedirectHandler

from PIL import Image, ImageChops, ImageStat

SITE = 'https://thequietworkshq.com/'
MAX_BYTES = 8_000_000


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def get(url):
    request = Request(url, headers={'User-Agent': 'The Quiet Works thumbnail check',
                                    'Cache-Control': 'no-cache'})
    for attempt in range(3):
        try:
            with build_opener(NoRedirect).open(request, timeout=16) as response:
                data = response.read(MAX_BYTES + 1)
                if response.status != 200 or not data or len(data) > MAX_BYTES:
                    raise ValueError('invalid response')
                return data
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def variants(row):
    video, kind, name = row['id'], row['kind'], row['img']
    if not re.fullmatch(r'[\w-]{11}', video, re.ASCII):
        raise ValueError('invalid video ID')
    if kind == 'short' and re.fullmatch(r'img/v/short-' + re.escape(video) + r'-[a-f0-9]{8}-540\.webp', name):
        return {name[:-8] + f'{w}.webp': (w, w * 16 // 9) for w in (270, 540)}
    if kind == 'long' and re.fullmatch(r'img/v/[a-z0-9-]+-[a-f0-9]{8}-1280\.jpg', name):
        images = {name[:-8] + f'{w}.webp': (w, w * 9 // 16) for w in (640, 960, 1280)}
        images[name] = (1280, 720)
        return images
    raise ValueError('unrecognized thumbnail path')


def inventory():
    rows = json.loads(Path('thumbs.json').read_bytes())
    seen, allowed = set(), set()
    for row in rows:
        files = variants(row)
        if row['id'] in seen or allowed.intersection(files):
            raise ValueError('duplicate manifest entry')
        for filename in files:
            p = Path(filename)
            if not p.is_file() or p.resolve() != Path.cwd() / p:
                raise ValueError('missing or indirect image file')
        allowed.update(files)
        seen.add(row['id'])
    if not rows:
        raise ValueError('empty manifest')
    return rows, sorted(allowed)


def read_image(raw, fmt, size=None):
    with Image.open(BytesIO(raw), formats=(fmt,)) as im:
        if im.width * im.height > 20_000_000 or getattr(im, 'is_animated', False):
            raise ValueError('invalid image dimensions or animation')
        if size and im.size != size:
            raise ValueError('wrong local size')
        image = im.convert('RGB')
    image.info.clear()
    return image


def youtube(video, name, portrait=False):
    image = read_image(get(f'https://i.ytimg.com/vi/{video}/{name}.jpg'), 'JPEG')
    w, h = image.size
    target = 9 / 16 if portrait else 16 / 9
    if min(w, h) < (540 if portrait else 720) or abs(w / h - target) > .004:
        raise ValueError('missing high-resolution cover or incorrect orientation')
    if max(ImageStat.Stat(image.resize((64, 64))).stddev) < 6:
        raise ValueError('blank cover')
    return image


def difference(a, b):
    # Downsample before comparing to ignore ordinary JPEG/WebP compression noise.
    size = (90, 160) if a.width < a.height else (160, 90)
    delta = ImageChops.difference(a.resize(size), b.resize(size))
    return sum(ImageStat.Stat(delta).mean) / 3


def source(row):
    video = row['id']
    wide = youtube(video, 'maxresdefault')
    if row['kind'] == 'short':
        main = youtube(video, 'sardefault', portrait=True)
        # Cross-check the vertical cover against the center of YouTube's player poster.
        width = round(wide.height * 9 / 16)
        x = (wide.width - width) // 2
        witness = wide.crop((x, 0, x + width, wide.height))
    else:
        main = wide
        witness = youtube(video, 'hq720')
    if difference(main, witness) > 4:
        raise ValueError('YouTube renditions disagree; retry later')
    return main


def changes(row, image):
    todo = {}
    for path, size in variants(row).items():
        fmt = 'JPEG' if path.endswith('.jpg') else 'WEBP'
        current = read_image(Path(path).read_bytes(), fmt, size)
        scaled = image.resize(size, Image.Resampling.LANCZOS)
        if difference(current, scaled) < 1.5:
            continue
        out = BytesIO()
        scaled.save(out, format=fmt, quality=90, **({'optimize': True} if fmt == 'JPEG' else {'method': 5}))
        data = out.getvalue()
        if len(data) > 900_000 or difference(read_image(data, fmt, size), scaled) > 3:
            raise ValueError('encoded cover failed quality check')
        todo[path] = data
    return todo


def sync(rows):
    changed, failed = [], []
    for row in rows:
        video = row['id']
        try:
            data = changes(row, source(row))
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            print(f'::warning title=Thumbnail retained::{video}: {type(exc).__name__} - {str(exc)[:120]}')
            failed.append(video)
            continue
        for path, raw in data.items():
            Path(path).write_bytes(raw)
        changed.extend(data)
        print(video, 'updated' if data else 'matched', len(data))
    return changed, failed


def verify(paths):
    bad = []
    for name in paths:
        data = Path(name).read_bytes()
        try:
            live = get(SITE + name + '?check=' + sha256(data).hexdigest()[:16])
            if data == live:
                continue
        except (OSError, ValueError):
            pass
        bad.append(name)
    print('Public images:', len(paths) - len(bad), 'of', len(paths), 'matched')
    return not bad


def main():
    rows, allowed = inventory()
    if sys.argv[1:] == ['--verify']:
        return 0 if verify(allowed) else 1
    if sys.argv[1:] != ['--sync']:
        raise SystemExit('Use --sync or --verify')
    changed, failed = sync(rows)
    if not set(changed).issubset(allowed):
        raise ValueError('unexpected write')
    print(len(changed), 'changed sizes;', len(failed), 'unverified videos')
    # Publish valid replacements independently. Report any retained images at the end.
    if failed:
        return 3
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
