"""Public routes and BCP 47 locale codes shared by both generators and the checker."""

from functools import lru_cache
from hashlib import sha256
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = 'https://quackoslavsoft.ru'
LANGUAGES = {
    'ru': ('Русский', 'Язык', 'ru_RU'),
    'en': ('English', 'Language', 'en_US'),
    'es': ('Español', 'Idioma', 'es_ES'),
    'pt-BR': ('Português (Brasil)', 'Idioma', 'pt_BR'),
    'fr': ('Français', 'Langue', 'fr_FR'),
    'de': ('Deutsch', 'Sprache', 'de_DE'),
    'it': ('Italiano', 'Lingua', 'it_IT'),
    'tr': ('Türkçe', 'Dil', 'tr_TR'),
    'id': ('Bahasa Indonesia', 'Bahasa', 'id_ID'),
    'zh-CN': ('简体中文', '语言', 'zh_CN'),
    'ja': ('日本語', '言語', 'ja_JP'),
}
ROUTES = {
    'home': ('', ''),
    'shift': ('quack-shift', ''),
    'shift-support': ('quack-shift', 'support'),
    'shift-privacy': ('quack-shift', 'privacy'),
    'games-privacy': ('games', 'privacy'),
    'solitaire-privacy': ('games', 'solitaire/privacy'),
    'caravan-privacy': ('games', 'caravan/privacy'),
}
FEATURED = ('spider', 'durak')
SCREENS = {
    'caravan': ('island', 'crocodile'),
    'spider': ('table', 'menu', 'combo', 'cards'),
    'durak': ('attack', 'opponents', 'defense', 'decks'),
    'forty-thieves': ('table', 'menu', 'album', 'queen'),
    **{slug: ('table', 'rules') for slug in (
        'tripeaks', 'pyramid', 'poker-square', 'accordion', 'calculation',
    )},
}
APP_STORE_IDS = {
    'spider': '6843645378',
    'durak': '6843645181',
    'tripeaks': '6844260984',
    'pyramid': '6844261044',
    'forty-thieves': '6844260584',
    'poker-square': '6844261052',
    'accordion': '6844261114',
    'calculation': '6844261237',
}
RUSTORE_PACKAGES = {'durak': 'ru.quackoslavsoft.durak'}
ROBOTS = '<meta name="robots" content="max-image-preview:large">'


def store_id(locale, slug):
    # The games are unavailable in the mainland China storefront.
    return APP_STORE_IDS.get(slug) if locale != 'zh-CN' else None


def store_page(slug):
    return f'https://apps.apple.com/app/id{APP_STORE_IDS[slug]}'


def storefronts(locale, slug):
    """Public destinations without attribution parameters, in display order."""
    pages = {}
    if store_id(locale, slug):
        pages['App Store'] = store_page(slug)
    if slug in RUSTORE_PACKAGES:
        pages['RuStore'] = f'https://www.rustore.ru/catalog/app/{RUSTORE_PACKAGES[slug]}'
    return pages


def store_link(locale, slug, name, *, source):
    style = 'button button-primary' if source == 'game' else 'store-link'
    links = []
    for market, url in storefronts(locale, slug).items():
        language = ''
        if market == 'App Store':
            campaign = slug.replace('-', '_') + '_' + source
            url = f'https://apps.apple.com/app/apple-store/id{APP_STORE_IDS[slug]}?pt=129492543&ct={campaign}&mt=8'
        else:
            url += f'?utm_source=quackoslavsoft&utm_medium=website&utm_campaign={slug}_launch'
            language = ' hreflang="ru"'
        links.append(f'<a class="{style}" href="{escape(url)}"{language} aria-label="{escape(name)} · {market}">{market}</a>')
    if source != 'game' and len(links) > 1:
        return f'<span class="store-pair">{"".join(links)}</span>'
    return ''.join(links)


def locale_path(base, locale, slug=''):
    parts = [part for part in (base, '' if locale == 'ru' else locale.lower(), slug) if part]
    return '/' + '/'.join(parts) + ('/' if parts else '')


def route_path(route, locale):
    base, slug = ROUTES[route]
    return locale_path(base, locale, slug)


def game_path(locale, slug=''):
    return locale_path('games', locale, slug)


def publisher():
    return {'@type': 'Organization', '@id': ORIGIN + '/#studio', 'name': 'Quackoslav Software',
            'url': ORIGIN + '/', 'logo': ORIGIN + '/assets/quackoslav-logo.png',
            'email': 'support@quackoslavsoft.ru'}


def website():
    return {'@type': 'WebSite', '@id': ORIGIN + '/#website', 'name': 'Quackoslav Software',
            'alternateName': 'Крякослав Софт', 'url': ORIGIN + '/',
            'inLanguage': list(LANGUAGES), 'publisher': publisher()}


def screen_paths(locale, slug):
    if slug not in SCREENS:
        return []
    if slug == 'caravan':
        locale = 'ru'  # Every locale shows the same Russian interface.
    paths = [f'/games/media/{locale.lower()}/{slug}-{scene}.webp' for scene in SCREENS[slug]]
    # Keep the original publicly linked URLs for the two Russian table shots.
    if locale == 'ru' and slug in FEATURED:
        paths[0] = f'/games/media/{slug}-table.webp'
    return [versioned(path) for path in paths]


def thumbnail(path, width):
    """Use a content-addressed second size. The full image stays at its public URL."""
    image = path.split('?')[0]
    stamp = versioned(image).split('?v=')[1]
    return f'/games/media/preview/{stamp}-{width}.webp'


def srcset(path, width, original_width, sizes):
    small = thumbnail(path, width)
    return f'srcset="{small} {width}w, {path} {original_width}w" sizes="{sizes}"'


@lru_cache(maxsize=None)
def versioned(path):
    """Give browsers a new cache key when a stylesheet or screenshot changes."""
    digest = sha256((ROOT / path.lstrip('/')).read_bytes()).hexdigest()[:12]
    return f'{path}?v={digest}'
