"""Public routes and BCP 47 locale codes shared by both generators and the checker."""

from functools import lru_cache
from hashlib import sha256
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
}
FEATURED = ('spider', 'durak')
ROBOTS = '<meta name="robots" content="max-image-preview:large">'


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
