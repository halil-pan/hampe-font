# SPDX-License-Identifier: OFL-1.1
"""Download pinned font inputs and reject bytes that do not match the lock file."""
import hashlib
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def fetch_sources():
    cache = ROOT / '.cache'
    cache.mkdir(exist_ok=True)
    lock = json.loads((ROOT / 'sources.lock.json').read_text())
    for entry in lock['files']:
        path = cache / entry['file']
        if not path.exists():
            with urllib.request.urlopen(entry['url'], timeout=90) as response:
                data = response.read()
            if hashlib.sha256(data).hexdigest() != entry['sha256']:
                raise ValueError('Downloaded source checksum mismatch: ' + entry['file'])
            path.write_bytes(data)
        if hashlib.sha256(path.read_bytes()).hexdigest() != entry['sha256']:
            raise ValueError('Cached source checksum mismatch: ' + entry['file'])
    return cache

if __name__ == '__main__':
    print(fetch_sources())
