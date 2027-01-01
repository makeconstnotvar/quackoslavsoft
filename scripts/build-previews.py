#!/usr/bin/env python3
"""Create responsive WebP variants of the published game art with libwebp."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import struct
import subprocess

from site_config import LANGUAGES, ROOT, SCREENS, screen_paths, thumbnail


def valid(job):
    """Every generated preview is a single, opaque, lossy VP8 frame."""
    path, _, width = job
    if not path.is_file():
        return False
    with path.open('rb') as image:
        header = image.read(30)
    if (len(header) != 30 or header[8:16] != b'WEBPVP8 '
            or struct.unpack_from('<H', header, 26)[0] != width):
        return False
    return subprocess.run(['dwebp', '-quiet', str(path), '-o', '/dev/null']).returncode == 0


def generate(job):
    path, source, width = job
    result = subprocess.run(['cwebp', '-quiet', '-q', '87', '-m', '5', '-sharp_yuv',
                             '-resize', str(width), '0', str(source), '-o', '-'],
                            check=True, stdout=subprocess.PIPE)
    path.write_bytes(result.stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='report missing or stale files without writing')
    args = parser.parse_args()
    media = ROOT / 'games/media'
    destination = media / 'preview'
    expected = {}
    games = json.loads((ROOT / 'content/games/interface-languages.json').read_text(encoding='utf-8'))
    assets = {f'/games/media/{slug}.webp': 160 for slug in games}
    for locale in LANGUAGES:
        for slug in SCREENS:
            assets.update({url.split('?')[0]: 540 for url in screen_paths(locale, slug)})
    for url, width in assets.items():
        source = ROOT / url.lstrip('/')
        path = ROOT / thumbnail(url, width).lstrip('/')
        expected[path] = (path, source, width)
    with ThreadPoolExecutor(max_workers=4) as pool:
        missing = [job for job, ok in zip(expected.values(), pool.map(valid, expected.values())) if not ok]
    stale = set(destination.glob('*.webp')) - expected.keys()
    if args.check:
        if missing or stale:
            parser.error(f'{len(missing)} missing or invalid and {len(stale)} stale previews. Run scripts/build-previews.py')
    else:
        destination.mkdir(exist_ok=True)
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(generate, missing))
        for path in sorted(stale):
            print(f'Unused preview, review before removing: {path.relative_to(ROOT)}')
    print(f'{len(expected)} previews, {len(missing)} to encode, {len(stale)} unused')


if __name__ == '__main__':
    main()
