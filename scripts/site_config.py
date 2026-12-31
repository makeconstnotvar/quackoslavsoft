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
ROBOTS = '<meta name="robots" content="max-image-preview:large">'


def store_id(locale, slug):
    # The games are unavailable in the mainland China storefront.
    return APP_STORE_IDS.get(slug) if locale != 'zh-CN' else None


def store_page(slug):
    return f'https://apps.apple.com/app/id{APP_STORE_IDS[slug]}'


def store_link(locale, slug, name, *, source):
    app_id = store_id(locale, slug)
    if not app_id:
        return ''
    campaign = slug.replace('-', '_') + '_' + source
    url = f'https://apps.apple.com/app/apple-store/id{app_id}?pt=129492543&ct={campaign}&mt=8'
    style = 'button button-primary' if source == 'game' else 'store-link'
    return f'<a class="{style}" href="{escape(url)}" aria-label="{escape(name)} · App Store">App Store</a>'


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


@lru_cache(maxsize=None)
def versioned(path):
    """Give browsers a new cache key when a stylesheet or screenshot changes."""
    digest = sha256((ROOT / path.lstrip('/')).read_bytes()).hexdigest()[:12]
    return f'{path}?v={digest}'
