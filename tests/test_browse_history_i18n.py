import ast
import json
import string
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / 'plugin.video.cda.client'
sys.path.insert(0, str(ADDON))
sys.path.insert(0, str(ROOT / 'scripts'))
from resources.lib import cda, history, i18n, progress
from localization import compile_po, messages


class BrowseTests(unittest.TestCase):
    def test_browse_routes_and_pagination_preserve_the_feed(self):
        self.assertEqual(cda.browse_url(), 'https://www.cda.pl/video')
        self.assertEqual(cda.browse_url('latest', 2), 'https://www.cda.pl/video/najnowsze/p2')
        self.assertEqual(cda.browse_url('top', 3), 'https://www.cda.pl/video/p3?k=miesiac&o=top')
        for feed, page in (('https://example.test', 1), ('latest', 0)):
            with self.assertRaises(ValueError):
                cda.browse_url(feed, page)

    def test_latest_list_layout_reads_cards_but_not_embedded_player_duplicates(self):
        html = '''<div class="videoInfo"><div><img class="videoMiniaturka"
        src="//images.example/thumbnail.jpg" title="Example description"><span class="timeElem">01:20</span></div>
        <div><a class="link-title-visit titleVidPoczekalnia" href="/video/123abc">Example &amp; title
        <span class="flag-video-premium"> premium</span></a></div></div>
        <div class="playerBox"><a class="titleVid" href="/video/123abc">Example &amp; title</a></div>
        <a class="sbmNext" href="/video/najnowsze/p2">Next</a>'''
        items, more = cda.parse_search(html)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]['title'], 'Example & title')
        self.assertEqual(items[0]['duration'], 80)
        self.assertEqual(items[0]['description'], 'Example description')
        self.assertTrue(items[0]['premium'])
        self.assertTrue(more)


class HistoryTests(unittest.TestCase):
    def test_recent_unique_queries_keep_unicode_and_latest_spelling(self):
        with tempfile.TemporaryDirectory() as profile:
            history.record(profile, '  Zażółć   gęślą  ')
            history.record(profile, 'Other')
            history.record(profile, 'ZAŻÓŁĆ GĘŚLĄ')
            history.record(profile, '  ')
            self.assertEqual(history.load(profile), ['ZAŻÓŁĆ GĘŚLĄ', 'Other'])
            self.assertEqual(json.loads((Path(profile) / 'search_history.json').read_text()), history.load(profile))

    def test_history_is_bounded_and_can_be_cleared(self):
        with tempfile.TemporaryDirectory() as profile:
            for i in range(history.LIMIT + 3):
                history.record(profile, f'Query {i}')
            self.assertEqual(len(history.load(profile)), history.LIMIT)
            self.assertEqual(history.load(profile)[0], f'Query {history.LIMIT + 2}')
            history.clear(profile)
            history.clear(profile)
            self.assertEqual(history.load(profile), [])

    def test_invalid_or_missing_history_does_not_break_search(self):
        with tempfile.TemporaryDirectory() as profile:
            self.assertEqual(history.load(profile), [])
            path = Path(profile) / 'search_history.json'
            for data in ('{broken', '{"unexpected":1}', '[12,null,"good"]'):
                path.write_text(data)
                self.assertEqual(history.load(profile), ['good'] if data.startswith('[12') else [])
            history.record(profile, 'New query')
            self.assertEqual(history.load(profile)[0], 'New query')


class TranslationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = ADDON / 'resources/language'
        cls.english = messages(folder / 'resource.language.en_gb/strings.po')
        cls.polish = messages(folder / 'resource.language.pl_pl/strings.po')
        for path in folder.glob('*/strings.po'):
            compile_po(path)
        i18n.catalog.cache_clear()

    def test_all_runtime_labels_and_format_placeholders_are_translated(self):
        self.assertEqual(set(self.english), set(self.polish))
        for source, translation in self.polish.items():
            if not source:
                continue
            self.assertTrue(translation)
            fields = lambda value: {field for _, field, _, _ in string.Formatter().parse(value) if field}
            self.assertEqual(fields(source), fields(translation), source)
        for filename in ('addon.py', 'service.py', 'resources/lib/progress.py'):
            tree = ast.parse((ADDON / filename).read_text())
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'tr':
                    if node.args and isinstance(node.args[0], ast.Constant):
                        self.assertIn(node.args[0].value, self.polish)

    def test_polish_menu_errors_and_download_progress(self):
        kodi = SimpleNamespace(ISO_639_1=0, getLanguage=lambda code: 'pl')
        with patch.dict(sys.modules, {'xbmc': kodi}):
            self.assertEqual(i18n.tr('Search CDA'), 'Szukaj w CDA')
            self.assertEqual(i18n.tr('Browse CDA'), 'Przeglądaj CDA')
            self.assertEqual(i18n.tr('The download directory is unavailable.'), 'Katalog pobierania jest niedostępny.')
            message = progress.display(dict(stage='downloading', percent=10, downloaded_bytes=1024,
                                            total_bytes=10240, speed=100, eta=10, track=1, tracks=2))[1]
            self.assertIn('Pobieranie', message)
            self.assertIn('Pozostało około 00:10', message)

    def test_english_and_unknown_titles_remain_unchanged(self):
        kodi = SimpleNamespace(ISO_639_1=0, getLanguage=lambda code: 'en')
        with patch.dict(sys.modules, {'xbmc': kodi}):
            self.assertEqual(i18n.tr('Search CDA'), 'Search CDA')
        self.assertEqual(i18n.tr('Original video title'), 'Original video title')
