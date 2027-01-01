#!/usr/bin/env python3
"""Verify site metadata and links, with an optional live comparison."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from functools import partial
from html.parser import HTMLParser
from ipaddress import IPv4Address
import json
import re
import subprocess
from tempfile import NamedTemporaryFile
from urllib.parse import parse_qs, unquote, urldefrag, urljoin, urlsplit
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree

from site_config import (APP_STORE_IDS, FEATURED, LANGUAGES, ORIGIN, ROOT, RUSTORE_PACKAGES,
                         SCREENS, game_path, publisher, route_path, store_id, storefronts, thumbnail)

BOTS = ('Googlebot', 'bingbot', 'YandexBot', 'OAI-SearchBot', 'Claude-SearchBot',
        'PerplexityBot', 'Applebot', 'DuckDuckBot', 'ChatGPT-User', 'GPTBot', 'ClaudeBot', 'Googlebot-Image',
        'Claude-User', 'Perplexity-User', 'meta-webindexer', 'meta-externalfetcher', 'meta-externalagent')
ROBOTS_NAMES = {'robots', *(bot.lower() for bot in BOTS)}
NOINDEX = re.compile(r'\b(noindex|none|nosnippet|nofollow)\b|max-snippet\s*:\s*0\b', re.I)
NS = {'sm': 'http://www.sitemaps.org/schemas/sitemap/0.9', 'image': 'http://www.google.com/schemas/sitemap-image/1.1'}


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.lang = ''
        self.canonical = ''
        self.alternates = {}
        self.titles = []
        self._title = False
        self.noindex = False
        self.descriptions = []
        self.anchors = set()
        self.links = set()
        self.og = {}
        self.errors = []
        self.rustore_links = []
        self.store_links = []
        self._previous_link = ''
        self.apple_banners = []
        self.screens = []
        self.references = []
        self.headings = 0
        self.schemas = []
        self._schema = False
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if 'id' in attrs:
            if attrs['id'] in self.anchors:
                self.errors.append(f'duplicate id {attrs["id"]}')
            self.anchors.add(attrs['id'])
        if tag == 'html':
            self.lang = attrs.get('lang')
        elif tag == 'title':
            self.titles.append('')
            self._title = True
        elif tag == 'a' and 'href' in attrs:
            self.links.add(attrs['href'])
            if attrs['href'].startswith('https://apps.apple.com/'):
                target = urlsplit(attrs['href'])
                query = parse_qs(target.query)
                self.store_links.append((self._previous_link, target.path.split('/')[-1],
                                         query.get('ct', []), query.get('pt', [])))
            if attrs['href'].startswith('https://www.rustore.ru/'):
                self.rustore_links.append(attrs['href'])
            self._previous_link = attrs['href']
        elif tag == 'img':
            src = attrs.get('src', '')
            if not all(key in attrs for key in ('alt', 'width', 'height')):
                self.errors.append(f'image lacks alt or dimensions: {src}')
            screen = 'game-screen' in attrs.get('class', '').split()
            if screen:
                self.screens.append((src, attrs.get('alt', '').strip()))
            if 'srcset' in attrs:
                width, full = (540, 804) if screen else (160, 320)
                small = thumbnail(src, width)
                if attrs['srcset'] != f'{small} {width}w, {src} {full}w' or not attrs.get('sizes'):
                    self.errors.append(f'unexpected responsive sources for {src}')
                self.references.append(small)
            elif screen:
                self.errors.append(f'missing responsive image for {src}')
        elif tag == 'h1':
            self.headings += 1
        elif tag == 'link' and attrs.get('rel') == 'alternate':
            if attrs['hreflang'] in self.alternates:
                self.errors.append(f'duplicate alternate {attrs["hreflang"]}')
            self.alternates[attrs['hreflang']] = attrs['href']
        elif tag == 'link' and attrs.get('rel') == 'canonical':
            if self.canonical:
                self.errors.append('duplicate canonical')
            self.canonical = attrs['href']
        elif tag == 'meta' and attrs.get('property', '').startswith('og:'):
            self.og[attrs['property'][3:]] = attrs['content']
        elif tag == 'meta' and attrs.get('name') == 'description':
            self.descriptions.append(attrs['content'])
        elif tag == 'meta' and attrs.get('name') == 'apple-itunes-app':
            self.apple_banners.append(attrs.get('content'))
        elif tag == 'meta' and attrs.get('name', '').lower() in ROBOTS_NAMES:
            if NOINDEX.search(attrs.get('content', '')):
                self.noindex = True
        elif tag == 'script':
            self._schema = attrs.get('type') == 'application/ld+json'
        self.references.extend(attrs[key] for key in ('href', 'src') if key in attrs)
        if tag == 'meta' and attrs.get('property') == 'og:image':
            self.references.append(attrs['content'])

    def handle_endtag(self, tag):
        if tag == 'script':
            self._schema = False
        elif tag == 'title':
            self._title = False

    def handle_data(self, data):
        if self._schema:
            self.schemas.append(json.loads(data))
        elif self._title:
            self.titles[-1] += data


def local_file(path):
    name = unquote(path.lstrip('/'))
    return ROOT / (name + 'index.html' if path.endswith('/') else name)


def check_screens(url, page, images):
    path = urlsplit(url).path
    slug = path.rstrip('/').split('/')[-1]
    if not path.startswith('/games/') or slug not in SCREENS:
        return not images and not page.screens
    screens = [urljoin(url, src) for src, _ in page.screens]
    if len(screens) != len(SCREENS[slug]) or len(set(screens)) != len(screens) or screens != images:
        return False
    if not all(urlsplit(src).path.lower().endswith('.webp') and alt for src, alt in page.screens):
        return False
    game = page.schemas[0].get('mainEntity') if len(page.schemas) == 1 else None
    return (isinstance(game, dict) and game.get('screenshot') == screens
            and page.schemas[0].get('primaryImageOfPage', {}).get('contentUrl') == screens[0])


def check_store(path, page):
    # Game pages promote one app. The catalog and homepage link to multiple apps.
    lang = page.lang
    slug = path.rstrip('/').split('/')[-1]
    app_id = store_id(lang, slug) if path == game_path(lang, slug) else None
    if page.apple_banners != ([f'app-id={app_id}'] if app_id else []):
        return False
    def target(key, source):
        token = key.replace('-', '_') + '_' + source
        return ('id' + APP_STORE_IDS[key], [token], ['129492543'])

    if path == route_path('home', lang):
        games, source = FEATURED, 'home'
    elif path == game_path(lang):
        games, source = APP_STORE_IDS.keys() | RUSTORE_PACKAGES.keys(), 'catalog'
    elif path.startswith('/games/') and not path.endswith('/privacy/'):
        if len(page.schemas) != 1:
            return False
        game = page.schemas[0].get('mainEntity', {})
        games, source = [slug], 'game'
        urls = list(storefronts(lang, slug).values())
        install = game.get('installUrl', [])
        offers = game.get('offers', [])
        if (game.get('@type') != 'VideoGame' or game.get('url') != ORIGIN + path
                or ([install] if isinstance(install, str) else install) != urls
                or [offer.get('url') for offer in offers] != urls
                or any(offer.get('@type') != 'Offer' or offer.get('price') != 0 for offer in offers)
                or bool(urls) != game.get('isAccessibleForFree', False)
                or ('Android' in game.get('gamePlatform', [])) != (slug in RUSTORE_PACKAGES)
                or ('iOS' in game.get('operatingSystem', [])) != bool(app_id or slug == 'caravan')):
            return False
    else:
        return not page.store_links and not page.rustore_links
    expected_android = [
        f'https://www.rustore.ru/catalog/app/{RUSTORE_PACKAGES[key]}?utm_source=quackoslavsoft&utm_medium=website&utm_campaign={key}_launch'
        for key in games if key in RUSTORE_PACKAGES]
    if sorted(page.rustore_links) != sorted(expected_android):
        return False
    if source == 'game':
        return [link[1:] for link in page.store_links] == ([target(slug, source)] if app_id else [])
    expected = [(game_path(lang, key), *target(key, source)) for key in games if store_id(lang, key)]
    return sorted(page.store_links) == sorted(expected)


def unreachable(links, pages, language):
    """Measure real click depth separately in each language, excluding locale menus."""
    same = {url for url, page in pages.items() if page.lang == language}
    reached = {ORIGIN + route_path('home', language)}
    for _ in range(3):
        reached |= {target for url in reached for target in links.get(url, ()) if target in same}
    return same - reached


def published_check(task, options):
    url, ua = task
    try:
        expected = local_file(urlsplit(url).path).read_bytes()
        # A file lets curl discard partial response bodies on retries.
        with NamedTemporaryFile() as response:
            result = subprocess.run([
                'curl', '-q', '-sS', '--noproxy', '*', '--connect-timeout', '8', '--max-time', '20',
                '--retry', '2', '--retry-max-time', '40', '--retry-connrefused', *options,
                '--user-agent', ua, '--header', 'Cache-Control: no-cache', '--output', response.name,
                '--dump-header', '-', '--write-out', '%{http_code}', url,
            ], capture_output=True, text=True, encoding='latin-1')
            if result.returncode:
                return f'{ua}: {url}: {result.stderr.strip()}'
            *headers, status = result.stdout.splitlines()
            if status != '200':
                return f'{ua}: {url} returned HTTP {status}'
            if any(h.lower().startswith('x-robots-tag:') and NOINDEX.search(h) for h in headers):
                return f'{ua}: {url} returned X-Robots-Tag: noindex'
            if response.read() != expected:
                return f'{ua}: {url} differs from the local file'
    except OSError as error:
        return f'{ua}: {url}: {error}'
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--published', action='store_true', help='compare all public pages and linked files over HTTPS')
    parser.add_argument('--resolve', metavar='IP', type=IPv4Address, help='pin the site hostname to one IPv4 address')
    parser.add_argument('--interface', help='send HTTPS requests via this network interface')
    args = parser.parse_args()
    if not args.published and (args.resolve or args.interface):
        parser.error('--resolve and --interface require --published')
    sitemap = ElementTree.parse(ROOT / 'sitemap.xml')
    entries = sitemap.findall('sm:url', NS)
    urls = [entry.findtext('sm:loc', '', NS) for entry in entries]
    problems, pages = [], {}
    if not urls or len(urls) != len(set(urls)):
        problems.append('The sitemap must contain unique page locations')
    public = {'games', 'quack-shift', 'assets', *(code.lower() for code in LANGUAGES if code != 'ru')}
    indexes = {ROOT / 'index.html'}
    for directory in public:
        indexes.update((ROOT / directory).rglob('index.html'))
    for entry, url in zip(entries, urls):
        stamp = entry.findtext('sm:lastmod', '', NS)
        try:
            modified = date.fromisoformat(stamp)
        except ValueError:
            modified = None
        if modified is None or modified.isoformat() != stamp or modified > date.today():
            problems.append(f'{url}: missing, invalid or future lastmod date')
        path = urlsplit(url).path
        index = local_file(path)
        if url != ORIGIN + path or not path.endswith('/') or index not in indexes or not index.is_file():
            problems.append(f'{url}: sitemap location does not map to a local index.html')
            continue
        indexes.remove(index)
        pages[url] = Page(index.read_text(encoding='utf-8'))
        images = [item.text for item in entry.findall('image:image/image:loc', NS)]
        if not check_screens(url, pages[url], images):
            problems.append(f'{url}: expected matching game screenshots and alt text in HTML, schema and sitemap')
    for missing in sorted(indexes):
        problems.append(f'{missing.relative_to(ROOT)}: missing from sitemap')

    assets = {'/sitemap.xml', '/robots.txt', '/llms.txt', urlsplit(publisher()['logo']).path}
    google = ROOT / 'googlee4ac2693a48dec5d.html'
    if not google.is_file() or google.read_text().strip() != f'google-site-verification: {google.name}':
        problems.append('Missing or invalid Google Search Console verification file')
    assets.add('/' + google.name)
    keys = [key for key in ROOT.glob('*.txt') if re.fullmatch('[a-f0-9]{32}', key.stem)]
    if not keys:
        problems.append('Missing public IndexNow verification key')
    for key in keys:
        if key.read_text(encoding='utf-8').strip() != key.stem:
            problems.append(f'{key.name}: IndexNow key does not match filename')
        assets.add('/' + key.name)
    titles = {}
    descriptions = {}
    links = {url: set() for url in pages}
    for url, page in pages.items():
        problems.extend(f'{url}: {error}' for error in page.errors)
        if (page.og.get('url') != url or [page.og.get('title')] != page.titles
                or [page.og.get('description')] != page.descriptions or not page.og.get('image')):
            problems.append(f'{url}: Open Graph and page metadata disagree')
        if (len(page.schemas) != 1 or page.schemas[0].get('url') != url
                or page.schemas[0].get('inLanguage') != page.lang
                or [page.schemas[0].get('description')] != page.descriptions
                or page.schemas[0].get('isPartOf', {}).get('@id') != ORIGIN + '/#website'):
            problems.append(f'{url}: expected matching localized page schema')
        if page.lang not in LANGUAGES or page.headings != 1 or page.canonical != url:
            problems.append(f'{url}: expected supported locale, one H1, and a self canonical')
        if page.noindex:
            problems.append(f'{url}: robots meta disallows indexing')
        if len(page.titles) != 1 or not page.titles[0].strip():
            problems.append(f'{url}: expected one non-empty title')
        else:
            title = ' '.join(page.titles[0].split())
            if title in titles:
                problems.append(f'{url}: duplicate title with {titles[title]}')
            titles[title] = url
        if len(page.descriptions) != 1 or not page.descriptions[0]:
            problems.append(f'{url}: expected one non-empty description')
        elif page.descriptions[0] in descriptions:
            problems.append(f'{url}: duplicate description with {descriptions[page.descriptions[0]]}')
        else:
            descriptions[page.descriptions[0]] = url
        if (set(page.alternates) != set(LANGUAGES) | {'x-default'} or page.alternates.get(page.lang) != url
                or page.alternates.get('x-default') != page.alternates.get('en')):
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
                elif reference in page.links:
                    links[url].add(ORIGIN + path)
            else:
                assets.add(path + ('?' + target.query if target.query else ''))
        path = urlsplit(url).path
        if page.lang in LANGUAGES and not check_store(path, page):
            problems.append(f'{url}: wrong App Store/RuStore links, Smart App Banner, platforms or offers')
    for language in LANGUAGES:
        for url in sorted(unreachable(links, pages, language)):
            problems.append(f'{url}: more than three links from the localized homepage')

    for path in assets:
        if not local_file(urlsplit(path).path).is_file():
            problems.append(f'{path}: missing site asset')
    for reference in re.findall(r'\]\((https?://[^)]+)\)', (ROOT / 'llms.txt').read_text(encoding='utf-8')):
        if reference.startswith(ORIGIN + '/'):
            base, fragment = urldefrag(reference)
            if base in pages:
                if fragment and unquote(fragment) not in pages[base].anchors:
                    problems.append(f'{reference}: unknown llms.txt section')
            elif base.removeprefix(ORIGIN) not in assets:
                problems.append(f'{reference}: unknown llms.txt link')
    robots = RobotFileParser()
    robots.parse((ROOT / 'robots.txt').read_text(encoding='utf-8').splitlines())
    crawl_urls = urls + [ORIGIN + path for path in assets if urlsplit(path).path.endswith('.webp')]
    for bot in BOTS:
        if ORIGIN + '/sitemap.xml' not in (robots.site_maps() or []) or any(not robots.can_fetch(bot, url) for url in crawl_urls):
            problems.append(f'{bot}: robots.txt must list the sitemap and allow every page and WebP image')

    if args.published and not problems:
        options = []
        if args.resolve:
            options.extend(['--resolve', f'{urlsplit(ORIGIN).hostname}:443:{args.resolve}'])
        if args.interface:
            options.extend(['--interface', args.interface])
        tasks = [(url, 'QuackoslavSoftSiteCheck/1.0') for url in urls]
        tasks.extend((ORIGIN + path, 'QuackoslavSoftSiteCheck/1.0') for path in sorted(assets))
        samples = ('/', '/robots.txt', '/sitemap.xml', '/llms.txt', '/quack-shift/', '/games/', '/games/durak/', '/games/spider/',
                   '/games/zh-cn/spider/', '/games/en/klondike/')
        tasks.extend((ORIGIN + path, bot) for bot in BOTS for path in samples)
        tasks.extend((ORIGIN + path, 'Googlebot-Image') for path in sorted(assets) if urlsplit(path).path.endswith('.webp'))
        with ThreadPoolExecutor(max_workers=10) as executor:
            check = partial(published_check, options=options)
            problems.extend(message for message in executor.map(check, tasks) if message)

    if problems:
        parser.exit(1, '\n'.join(problems) + '\n')
    status = ' and HTTPS publication' if args.published else ''
    print(f'Checked {len(pages)} pages, {len(assets)} linked files, crawler access{status}.')


if __name__ == '__main__':
    main()
