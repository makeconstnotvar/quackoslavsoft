#!/usr/bin/env python3
"""Render maintained translations of the site's original Russian and English pages."""

import argparse
from collections import Counter
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys

from site_config import (FEATURED, LANGUAGES, ORIGIN, ROBOTS, ROOT, ROUTES,
                         game_path, publisher, route_path, srcset, store_link, versioned, website)

HOME_COPY = {
    'en': {
        'title': 'Quackoslav Software — Mac apps and card games',
        'description': 'Independent studio behind Press Hotkeys, Quack Shift, and the Quack Games collection of card games.',
        'eyebrow': 'Independent software studio',
        'headline': 'Mac apps and card games.',
        'lead': 'We make Mac apps for everyday work and card games for your next break.',
        'games': 'Card games',
    },
    'ru': {
        'title': 'Quackoslav Software — приложения для Mac и карточные игры',
        'description': 'Независимая студия Quackoslav Software. Приложения Press Hotkeys и Quack Shift для Mac и коллекция карточных игр Quack Games.',
        'eyebrow': 'Независимая студия',
        'headline': 'Приложения для Mac и карточные игры.',
        'lead': 'Делаем утилиты для работы на Mac, а для отдыха — пасьянсы и подкидного «Дурака».',
        'games': 'Карточные игры',
    },
}
TEXT_TAGS = {'title', 'h1', 'h2', 'h3', 'p', 'li', 'a', 'span'}
SKIP_CLASSES = {'brand', 'footer-brand', 'language', 'locale-menu'}
VOID_TAGS = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'}
INLINE_TAGS = {'a', 'br', 'em', 'span', 'strong'}
LITERAL_TEXT = {'Quack Shift', 'Press Hotkeys', 'QUACKOSLAV ✳'}


def source_path(route, language):
    return ROOT / route_path(route, language).lstrip('/') / 'index.html'


def update_home(source, language):
    copy = HOME_COPY[language]
    source = re.sub(r'(<title>).*?(</title>)', lambda match: match[1] + copy['title'] + match[2], source)
    for attr, key in [('name="description"', 'description'), ('property="og:title"', 'title'),
                      ('property="og:description"', 'description')]:
        source = re.sub(fr'(<meta {attr} content=")[^"]*(")',
                        lambda match: match[1] + copy[key] + match[2], source)
    for selector, key in [('class="eyebrow"><span class="eyebrow-dot"></span>', 'eyebrow'),
                          ('id="hero-title">', 'headline'), ('class="hero-lead">', 'lead')]:
        source = re.sub(f'({selector})[^<]*', lambda match: match[1] + (' ' if key == 'eyebrow' else '') + copy[key], source)
    games_path = game_path(language)
    games_link = f'<a href="{games_path}">{copy["games"]}</a>'
    if games_link not in source:
        source = source.replace('        <a href="#about">', f'        {games_link}\n        <a href="#about">', 1)
    games_button = f'<a class="button button-quiet" href="{games_path}">{copy["games"]}</a>'
    shift_path = route_path('shift', language)
    shift_button = f'<a class="button button-quiet" href="{shift_path}">Quack Shift</a>'
    if games_button not in source:
        source = source.replace('          <a class="button button-quiet" href="#contact">',
                                f'          {games_button}\n          {shift_button}\n          <a class="button button-quiet" href="#contact">', 1)
    if language == 'ru':
        source = source.replace('href="https://presshotkeys.com/"', 'href="https://presshotkeys.ru/"')
        source = source.replace('href="https://presshotkeys.com/ru/buy.html"', 'href="https://presshotkeys.ru/buy.html"')
    source = re.sub(r'(?m)^        <p><strong>(?:Press Hotkeys license:|Стоимость лицензии Press Hotkeys)[^\n]+\n', '', source)
    return source


class Element:
    def __init__(self, tag, attributes, start, open_end):
        self.tag = tag
        self.attributes = dict(attributes)
        self.start = start
        self.open_end = open_end
        self.end = open_end
        self.children = []


class Document(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=False)
        self.offsets = [0, *(match.end() for match in re.finditer('\n', source))]
        self.root = Element(None, [], 0, 0)
        self.stack = [self.root]
        self.feed(source)
        self.close()
        if len(self.stack) != 1:
            raise ValueError('Unclosed HTML element')

    def absolute_offset(self):
        line, column = self.getpos()
        return self.offsets[line - 1] + column

    def handle_starttag(self, tag, attrs):
        start = self.absolute_offset()
        element = Element(tag, attrs, start, start + len(self.get_starttag_text()))
        self.stack[-1].children.append(element)
        if tag not in VOID_TAGS:
            self.stack.append(element)

    def handle_endtag(self, tag):
        element = self.stack.pop()
        if element.tag != tag:
            raise ValueError(f'Mismatched HTML tags: {element.tag} and {tag}')
        element.end = self.absolute_offset()


def normalize_text(value):
    return html.unescape(re.sub(r'<[^>]*>', '', value)).strip()


def translatable(value):
    text = normalize_text(value)
    return bool(re.search(r'[A-Za-z]', text) and text not in LITERAL_TEXT and not re.fullmatch(r'\S+@\S+', text))


def attribute_segments(element, source):
    if 'data-policy-description' in element.attributes:
        return
    names = ('aria-label', 'alt')
    if element.tag == 'meta' and (element.attributes.get('name') == 'description' or
                                 element.attributes.get('property') in {'og:title', 'og:description'}):
        names += ('content',)
    for match in re.finditer(r'\s([a-z:-]+)="([^"]*)"', source[element.start:element.open_end]):
        if match[1] in names and translatable(match[2]):
            yield element.start + match.start(2), element.start + match.end(2), html.unescape(match[2]), True


def raw_segments(element, source):
    attributes = element.attributes
    if set(attributes.get('class', '').split()) & SKIP_CLASSES or attributes.get('hreflang'):
        if element.tag == 'a':
            yield from attribute_segments(element, source)
        return
    yield from attribute_segments(element, source)
    if element.tag in TEXT_TAGS and all(child.tag in INLINE_TAGS for child in element.children):
        value = source[element.open_end:element.end]
        if translatable(value):
            leading = len(value) - len(value.lstrip())
            trailing = len(value) - len(value.rstrip())
            yield element.open_end + leading, element.end - trailing, value.strip(), False
            return
    for child in element.children:
        yield from raw_segments(child, source)


def segments(source):
    return list(raw_segments(Document(source).root, source))


def read_original(route, language):
    source = source_path(route, language).read_text(encoding='utf-8')
    source = re.sub(r'(?s)  <!-- discovery -->.*?  <!-- /discovery -->\n', '', source)
    # Strip generated home content before extracting the English translation source.
    if route == 'home':
        source = re.sub(r'(?s) *<!-- featured -->.*?<!-- /featured -->\n', '', source)
        return update_home(source, language)
    return source


def translation_source(source):
    return list(dict.fromkeys(value for _, _, value, _ in segments(source)))


def translate_fragment(original, translated):
    # Retain formatting and link destinations while allowing the translator to move an inline element.
    tags = r'(<[^>]*>)'
    original_tags = re.findall(tags, original)
    pieces = re.split(tags, translated)
    if Counter(pieces[1::2]) != Counter(original_tags):
        raise ValueError(f'Inline HTML must match the source: {original!r}')
    pieces[::2] = [html.escape(html.unescape(text), quote=False) for text in pieces[::2]]
    safe_html = ''.join(pieces)
    Document(safe_html)
    return safe_html


def translate(source, translations, route, language):
    for start, end, value, attribute in reversed(segments(source)):
        try:
            translated = translations[value]
            replacement = html.escape(translated) if attribute else translate_fragment(value, translated)
        except ValueError as error:
            raise ValueError(f'{language} / {route}: {error}') from error
        source = source[:start] + replacement + source[end:]
    return source


def locale_menu(route, language):
    name, label, _ = LANGUAGES[language]
    links = []
    for code, (link_name, _, _) in LANGUAGES.items():
        current = ' aria-current="page"' if code == language else ''
        links.append(f'<li><a href="{route_path(route, code)}" lang="{code}" hreflang="{code}"{current}>{link_name}</a></li>')
    return f'<details class="locale-menu"><summary aria-label="{label}: {name}">{name}</summary><ul>{"".join(links)}</ul></details>'


def localize_links(source, language):
    routes = {route_path(route, 'en'): route_path(route, language) for route in ROUTES}
    routes[game_path('en')] = game_path(language)
    routes[game_path('en', 'caravan')] = game_path(language, 'caravan')

    def replace(match):
        domain, path = match.groups()
        return f'href="{domain or ""}{routes.get(path, path)}"'

    return re.sub(r'href="(https://quackoslavsoft\.ru)?(/[^"#]*)"', replace, source)


def update_navigation(source, route, language):
    menu = locale_menu(route, language)
    if '<details class="locale-menu">' in source:
        pattern = r'<details class="locale-menu">.*?</details>'
    elif route in ('games-privacy', 'solitaire-privacy'):
        pattern = r'<a href="[^"]+" hreflang="(?:en|ru)" lang="(?:en|ru)">[^<]+</a>'
    else:
        pattern = r'<a class="language"[^>]+>[^<]+</a>'
    source, count = re.subn(pattern, lambda match: menu, source, count=1, flags=re.DOTALL)
    if count != 1:
        raise ValueError(f'Language switcher missing in {language} / {route}')
    return source


def update_head(source, route, language):
    url = ORIGIN + route_path(route, language)
    canonical = f'<link rel="canonical" href="{url}">'
    alternates = [f'<link rel="alternate" hreflang="{code}" href="{ORIGIN}{route_path(route, code)}">'
                  for code in LANGUAGES]
    alternates.append(f'<link rel="alternate" hreflang="x-default" href="{ORIGIN}{route_path(route, "en")}">')
    source = re.sub(r'<html lang="[^"]+">', f'<html lang="{language}">', source, count=1)
    source = re.sub(r'(?m)^ *<link rel="alternate"[^>]*>(?:\n|(?=<link rel="alternate"))|<link rel="alternate"[^>]*>',
                    '', source)
    source = re.sub(r'(<meta property="og:url" content=")[^"]+("\s*>)',
                    lambda match: match[1] + url + match[2], source)
    og_locale = f'<meta property="og:locale" content="{LANGUAGES[language][2]}">'
    if '<meta property="og:locale"' in source:
        source = re.sub(r'<meta property="og:locale"[^>]*>', og_locale, source)
    elif '<meta property="og:type"' in source:
        source = source.replace('<meta property="og:type"', og_locale + '\n<meta property="og:type"', 1)
    if route in ('games-privacy', 'solitaire-privacy', 'caravan-privacy'):
        introduction = re.search(r'<p class="policy-date">[^<]+</p>\s*<p>([^<]+)</p>', source)[1]
        description = html.escape(html.unescape(introduction))
        tag = f'<meta name="description" content="{description}" data-policy-description>'
        source = re.sub(r'(?m)^  <meta [^\n]*data-policy-description>\n', '', source)
        source = source.replace('  <link rel="canonical"', f'  {tag}\n  <link rel="canonical"', 1)
    return re.sub(r'(?m)^( *)<link rel="canonical"[^>]*>',
                  lambda match: f'\n{match[1]}'.join([match[1] + canonical, *alternates]), source, count=1)


def add_featured_games(source, language):
    catalog = json.loads((ROOT / f'content/games/{language}.json').read_text(encoding='utf-8'))
    selection = json.loads((ROOT / 'content/games/selection.json').read_text(encoding='utf-8'))[language]
    links = []
    for slug in FEATURED:
        game = catalog['games'][slug]
        links.append(f'''          <li><a href="{game_path(language, slug)}">
            <img src="/games/media/{slug}.webp" {srcset(f'/games/media/{slug}.webp', 160, 320, "58px")} alt="" width="58" height="58">
            <span><strong>{html.escape(game["name"])}</strong>{html.escape(game["card"])}</span>
          </a>{store_link(language, slug, game["name"], source="home")}</li>''')
    block = ['        <!-- featured -->', '        <ul class="home-games" aria-label="Quack Games">',
             *links, '        </ul>',
             f'        <a class="choose-link" href="{game_path(language)}#choose">{html.escape(selection["heading"])}</a>',
             '        <!-- /featured -->']
    marker = '      </div>\n      <div class="hero-art"'
    if source.count(marker) != 1:
        raise ValueError('Missing homepage hero')
    return source.replace(marker, '\n'.join(block) + '\n' + marker)


def discovery(source, route, language):
    """Derive localized metadata from the final page, outside the translation inputs."""
    url = ORIGIN + route_path(route, language)
    title = html.unescape(re.search(r'<title>(.*?)</title>', source)[1])
    description = html.unescape(re.search(r'<meta name="description" content="([^"]+)"', source)[1])
    page = {'@context': 'https://schema.org', '@type': 'WebPage', 'url': url, 'inLanguage': language,
            'name': title, 'description': description, 'isPartOf': {'@id': ORIGIN + '/#website'}}
    tags = ['  <!-- discovery -->']
    if route == 'home':
        page['isPartOf'] = website()
        page['mainEntity'] = {'@id': ORIGIN + '/#studio'}
        tags.append('  <link rel="help" type="text/plain" href="/llms.txt" title="Quackoslav Software · llms.txt">')
    else:
        page['publisher'] = publisher()
    if route == 'shift':
        status = re.search(r'<p class="qs-status">([^<]+)</p>', source)[1]
        page['mainEntity'] = {
            '@type': 'SoftwareApplication', '@id': ORIGIN + '/quack-shift/#app', 'name': 'Quack Shift',
            'url': url, 'description': description, 'operatingSystem': 'macOS 13+',
            'softwareVersion': re.search(r'\d+\.\d+\.\d+', status)[0],
            'applicationCategory': 'UtilitiesApplication', 'isAccessibleForFree': True,
            'publisher': {'@id': ORIGIN + '/#studio'},
        }
    elif route in ('shift-support', 'shift-privacy'):
        page['about'] = {'@id': ORIGIN + '/quack-shift/#app', 'name': 'Quack Shift',
                         'url': ORIGIN + route_path('shift', language)}
    if 'property="og:type"' not in source:
        properties = {'type': 'website', 'site_name': 'Quackoslav Software', 'locale': LANGUAGES[language][2],
                      'title': title, 'description': description, 'url': url,
                      'image': ORIGIN + '/assets/quackoslav-social.png'}
        tags.extend(f'  <meta property="og:{k}" content="{html.escape(v)}">' for k, v in properties.items())
    schema = json.dumps(page, ensure_ascii=False, indent=2).replace('<', r'\u003c')
    tags.extend(['  <script type="application/ld+json">', schema, '  </script>', '  <!-- /discovery -->'])
    return source.replace('</head>', '\n'.join(tags) + '\n</head>', 1)


def render_original(source, route, language):
    source = update_head(update_navigation(source, route, language), route, language)
    source = re.sub(r'(<link rel="stylesheet" href=")(/[^"?]+\.css)(?:\?v=[a-f0-9]+)?(")',
                    lambda m: m[1] + versioned(m[2]) + m[3], source)
    if ROBOTS not in source:
        source = source.replace('<meta name="viewport"', ROBOTS + '\n  <meta name="viewport"', 1)
    if route == 'home':
        source = add_featured_games(source, language)
    return discovery(source, route, language)


def render_translation(source, route, language, translations):
    source = translate(source, translations, route, language)
    source = localize_links(source, language)
    if route == 'home':
        # The main navigation offers all languages. Use the footer slot for the localized catalog.
        source = re.sub(r'<a href="/" lang="ru" hreflang="ru">[^<]+</a>',
                        lambda match: f'<a href="{game_path(language)}">{html.escape(translations["Card games"])}</a>',
                        source)
    return render_original(source, route, language)


def load_translations(language, english):
    path = ROOT / 'content' / 'site' / f'{language}.json'
    values = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(values, dict) or values.keys() != english.keys():
        raise ValueError(f'{path.relative_to(ROOT)}: expected routes {", ".join(english)}')
    result = {}
    for route, originals in english.items():
        strings = values[route]
        if (not isinstance(strings, list) or len(strings) != len(originals) or
                any(not isinstance(value, str) or not value.strip() for value in strings)):
            raise ValueError(f'{path.relative_to(ROOT)}: expected {len(originals)} nonempty strings for {route}')
        result[route] = dict(zip(originals, strings))
    return result


def generate(originals, english):
    pages = {}
    for language in LANGUAGES:
        if language in ('ru', 'en'):
            for route in ROUTES:
                source = originals[route] if language == 'en' else read_original(route, language)
                pages[source_path(route, language)] = render_original(source, route, language)
        else:
            translations = load_translations(language, english)
            for route, source in originals.items():
                pages[source_path(route, language)] = render_translation(source, route, language, translations[route])
    return pages


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--extract', type=Path, help='save ordered English translation strings to JSON')
    parser.add_argument('--check', action='store_true', help='check that generated pages are up to date')
    args = parser.parse_args()
    originals = {route: read_original(route, 'en') for route in ROUTES}
    english = {route: translation_source(source) for route, source in originals.items()}
    if args.extract:
        args.extract.write_text(json.dumps(english, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        return 0

    try:
        reference = json.loads((ROOT / 'content/site/source.json').read_text(encoding='utf-8'))
        if english != reference:
            raise ValueError('English source changed. Extract it, review the locale strings, and update content/site/source.json.')
        pages = generate(originals, english)
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    stale = [path for path, source in pages.items()
             if not path.is_file() or path.read_text(encoding='utf-8') != source]
    if args.check:
        for path in stale:
            print(f'Stale: {path.relative_to(ROOT)}', file=sys.stderr)
        return int(bool(stale))

    for path in stale:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(pages[path], encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
