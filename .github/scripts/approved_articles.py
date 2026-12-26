"""Private approved copy for the existing public full-video importer.

Only the release step receives the Actions secret. It contains one compact
transport string, not a list to enumerate for publication. Look up candidates
using the IDs returned by the channel's validated public full-film feed.
"""
import base64
from datetime import datetime, timezone
import gzip
from hashlib import sha256
from io import BytesIO
import json
import re

from film_article import FORMAT

MAX_RECORD = 400_000
MAX_SECRET = 32_767  # Also fits a Windows editor's single environment variable.
MAX_INDEX = 96 * 1024


def _key(video):
    if not re.fullmatch(r'[A-Za-z0-9_-]{11}', video):
        raise ValueError('Invalid public film identifier')
    return sha256(video.encode('ascii')).hexdigest()


def pack(entries):
    """Local editor utility. Never print the return value or add it to Git."""
    index = {}
    for earliest, raw in entries:
        doc = json.loads(raw)
        key = _key(doc['id'])
        if (key in index or doc.get('format') != FORMAT or earliest.utcoffset() is None
                or not 0 < len(raw) <= MAX_RECORD):
            raise ValueError('Check duplicate films, release times and approved article records')
        index[key] = [earliest.astimezone(timezone.utc).isoformat(),
                      sha256(raw).hexdigest(), base64.b64encode(gzip.compress(raw, mtime=0)).decode('ascii')]
    envelope = json.dumps(index, sort_keys=True, separators=(',', ':')).encode()
    payload = base64.b64encode(gzip.compress(envelope, mtime=0)).decode('ascii')
    if not index or len(payload) > MAX_SECRET or len(envelope) > MAX_INDEX:
        raise ValueError('Check private article package size')
    return payload


def unpack(payload):
    if not payload:
        return {}
    try:
        if len(payload) > MAX_SECRET:
            raise ValueError
        with gzip.GzipFile(fileobj=BytesIO(base64.b64decode(payload, validate=True))) as stream:
            envelope = stream.read(MAX_INDEX + 1)
        if len(envelope) > MAX_INDEX:
            raise ValueError
        index = json.loads(envelope)
        if not isinstance(index, dict) or not index:
            raise ValueError
        for key, (stamp, digest, content) in index.items():
            if (not re.fullmatch('[a-f0-9]{64}', key) or not re.fullmatch('[a-f0-9]{64}', digest)
                    or datetime.fromisoformat(stamp).utcoffset() is None or not content
                    or not re.fullmatch('[A-Za-z0-9+/]+=*', content)):
                raise ValueError
    except Exception:
        # Keep values, decoder exceptions and private filenames out of public logs.
        raise ValueError('Invalid private article package') from None
    return index


def for_public_film(index, row, now):
    """Release times are a lower bound. They can never publish a film on their own."""
    published, video, *_ = row
    entry = index.get(_key(video))
    if entry is None or published > now or now < datetime.fromisoformat(entry[0]):
        return None
    _, digest, content = entry
    try:
        with gzip.GzipFile(fileobj=BytesIO(base64.b64decode(content, validate=True))) as stream:
            raw = stream.read(MAX_RECORD + 1)
        if len(raw) > MAX_RECORD or sha256(raw).hexdigest() != digest:
            raise ValueError
        doc = json.loads(raw)
        if doc.get('id') != video or doc.get('format') != FORMAT:
            raise ValueError
    except Exception:
        raise ValueError('Check the approved copy for this public film') from None
    return raw


def check_staged(records, staged):
    """Reject standalone records or changes to any existing editorial file."""
    from pathlib import Path
    import blog_sync
    from featured import PAGES
    added = {line.split('\t', 1)[1] for line in staged if line.startswith('A\t')}
    for record in records:
        video = Path(record).stem
        _key(video)
        if (record != '.github/episode-details/'+video+'.json' or record not in added
                or json.loads(blog_sync.local(record).read_bytes()).get('id') != video):
            raise ValueError('Unexpected editorial file')
        for lang in PAGES:
            prefix = ('' if lang == 'en' else lang+'/') + 'blog/'
            pages = [blog_sync.local(p).read_text('utf8') for p in added
                     if re.fullmatch(prefix+r'[a-z0-9-]+/index\.html', p)]
            hits = [p for p in pages if blog_sync.VIDEO.findall(p) == [video]]
            if (len(hits) != 1 or 'data-film-article="'+FORMAT+'"' not in hits[0]
                    or 'id="sources"' not in hits[0]):
                raise ValueError('A new record needs a matching sourced article in every language path')
