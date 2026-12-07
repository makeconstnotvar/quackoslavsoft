#!/usr/bin/env python3
"""Verify site metadata and links, with an optional live comparison."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
import json
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = 'https://quackoslavsoft.ru'
LANGUAGES = {'ru', 'en', 'es', 'pt-BR', 'fr', 'de', 'zh-CN', 'ja'}
BOTS = ('Googlebot', 'bingbot', 'YandexBot', 'OAI-SearchBot', 'Claude-SearchBot')


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.lang = ''
        self.canonical = ''
        self.alternates = {}
        self.descriptions = []
        self.anchors = set()
        self.references = []
        self.headings = 0
        self.schemas = []
        self._schema = False
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if 'id' in attrs:
            self.anchors.add(attrs['id'])
        if tag == 'html':
            self.lang = attrs.get('lang')
        elif tag == 'h1':
            self.headings += 1
        elif tag == 'link' and attrs.get('rel') == 'alternate':
            self.alternates[attrs['hreflang']] = attrs['href']
        elif tag == 'link' and attrs.get('rel') == 'canonical':
            self.canonical = attrs['href']
        elif tag == 'meta' and attrs.get('name') == 'description':
            self.descriptions.append(attrs['content'])
        elif tag == 'script':
            self._schema = attrs.get('type') == 'application/ld+json'
        self.references.extend(attrs[key] for key in ('href', 'src') if key in attrs)
        if tag == 'meta' and attrs.get('property') == 'og:image':
            self.references.append(attrs['content'])

    def handle_endtag(self, tag):
        if tag == 'script':
            self._schema = False

    def handle_data(self, data):
        if self._schema:
            self.schemas.append(json.loads(data))


def local_file(path):
    name = unquote(path.lstrip('/'))
    return ROOT / (name + 'index.html' if path.endswith('/') else name)


def published_check(task):
    url, ua = task
    try:
        expected = local_file(urlsplit(url).path).read_bytes()
        with urlopen(Request(url, headers={'User-Agent': ua, 'Cache-Control': 'no-cache'}), timeout=20) as response:
            if response.url != url or response.status != 200:
                return f'{ua}: {url} resolved to {response.url} (HTTP {response.status})'
            if 'noindex' in response.headers.get('X-Robots-Tag', '').lower():
                return f'{ua}: {url} returned X-Robots-Tag: noindex'
            if response.read() != expected:
                return f'{ua}: {url} differs from the local file'
    except OSError as error:
        return f'{ua}: {url}: {error}'
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--published', action='store_true', help='compare all public pages and linked files over HTTPS')
    args = parser.parse_args()
    sitemap = ElementTree.parse(ROOT / 'sitemap.xml')
    urls = [entry.text for entry in sitemap.findall('.//{http://www.sitemaps.org/schemas/sitemap/0.9}loc')]
    problems, pages = [], {}
    if not urls or len(urls) != len(set(urls)):
        problems.append('The sitemap must contain unique page locations')
    for url in urls:
        path = urlsplit(url).path
        if url == ORIGIN + path and path.endswith('/') and local_file(path).is_file():
            pages[url] = Page(local_file(path).read_text(encoding='utf-8'))
        else:
            problems.append(f'{url}: sitemap location does not map to a local index.html')

    assets = {'/sitemap.xml', '/robots.txt', '/llms.txt'}
    for url, page in pages.items():
        if page.lang not in LANGUAGES or page.headings != 1 or page.canonical != url:
            problems.append(f'{url}: expected supported locale, one H1, and a self canonical')
        if len(page.descriptions) != 1 or not page.descriptions[0]:
            problems.append(f'{url}: expected one non-empty description')
        if set(page.alternates) != LANGUAGES | {'x-default'} or page.alternates.get(page.lang) != url or page.alternates.get('x-default') != page.alternates.get('en'):
            problems.append(f'{url}: unexpected alternate language map')
        for language, target in page.alternates.items():
            if target not in pages or pages[target].alternates != page.alternates:
                problems.append(f'{url}: alternate {language} is missing or not reciprocal')
            elif language != 'x-default' and pages[target].lang != language:
                problems.append(f'{url}: alternate {target} has incorrect declared language')
        for reference in page.references:
            target = urlsplit(urljoin(url, reference))
            if f'{target.scheme}://{target.netloc}' != ORIGIN:
                continue
            path = target.path
            if not local_file(path).is_file():
                problems.append(f'{url}: missing internal target {reference}')
            elif path.endswith('/'):
                linked = pages.get(ORIGIN + path)
                if linked is None or (target.fragment and unquote(target.fragment) not in linked.anchors):
                    problems.append(f'{url}: internal page or anchor missing from the sitemap {reference}')
            else:
                assets.add(path)
        path = urlsplit(url).path
        if path.startswith('/games/') and not path.endswith('/privacy/'):
            if len(page.schemas) != 1 or page.schemas[0].get('url') != url or page.schemas[0].get('inLanguage') != page.lang:
                problems.append(f'{url}: expected matching game or catalog schema')

    robots = RobotFileParser()
    robots.parse((ROOT / 'robots.txt').read_text(encoding='utf-8').splitlines())
    for bot in BOTS:
        if ORIGIN + '/sitemap.xml' not in (robots.site_maps() or []) or any(not robots.can_fetch(bot, url) for url in urls):
            problems.append(f'{bot}: robots.txt must list the sitemap and allow every page')

    if args.published and not problems:
        tasks = [(url, 'QuackoslavSoftSiteCheck/1.0') for url in urls]
        tasks.extend((ORIGIN + path, 'QuackoslavSoftSiteCheck/1.0') for path in sorted(assets))
        samples = ('/robots.txt', '/games/', '/games/zh-cn/spider/', '/games/en/klondike/')
        tasks.extend((ORIGIN + path, bot) for bot in BOTS for path in samples)
        with ThreadPoolExecutor(max_workers=10) as executor:
            problems.extend(message for message in executor.map(published_check, tasks) if message)

    if problems:
        parser.exit(1, '\n'.join(problems) + '\n')
    status = ' and HTTPS publication' if args.published else ''
    print(f'Checked {len(pages)} pages, {len(assets)} linked files, crawler access{status}.')


if __name__ == '__main__':
    main()
