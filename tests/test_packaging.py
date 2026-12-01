import hashlib
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import build as builder
from check_package import check_package


class PackagingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.addon = self.root / 'plugin.video.cda.client'
        shutil.copytree(ROOT / self.addon.name, self.addon,
                        ignore=shutil.ignore_patterns('__pycache__', '*.pyc', '*.mo'))
        for name in ('LICENSE', 'THIRD_PARTY_NOTICES.md', 'requirements-dev.txt'):
            shutil.copyfile(ROOT / name, self.root / name)
        self.version = ET.parse(self.addon / 'addon.xml').getroot().get('version')
        self.root_patch = patch.object(builder, 'ROOT', self.root)
        self.addon_patch = patch.object(builder, 'ADDON', self.addon)
        self.root_patch.start()
        self.addon_patch.start()

    def tearDown(self):
        self.addon_patch.stop()
        self.root_patch.stop()
        self.temp.cleanup()

    def test_release_contains_runtime_dependencies_and_licenses_but_not_private_files(self):
        (self.addon / 'cookies.txt').write_text('PRIVATE_PACKAGE_FIXTURE')
        (self.addon / '.env').write_text('PRIVATE_PACKAGE_FIXTURE')
        profile = self.addon / 'userdata'
        profile.mkdir()
        (profile / 'search_history.json').write_text('["PRIVATE_PACKAGE_FIXTURE"]')
        archive = builder.build('v' + self.version)
        self.assertEqual(check_package(archive, 'v' + self.version), self.version)
        with ZipFile(archive) as package:
            self.assertFalse(any('PRIVATE_PACKAGE_FIXTURE' in package.read(name).decode('utf-8', errors='ignore')
                                 for name in package.namelist()))
            self.assertIn('plugin.video.cda.client/THIRD_PARTY_NOTICES.md', package.namelist())
            self.assertIn('plugin.video.cda.client/resources/lib/vendor/yt-dlp-LICENSE', package.namelist())

    def test_rebuild_is_stable_even_when_source_mtimes_change(self):
        archive = builder.build()
        first = hashlib.sha256(archive.read_bytes()).hexdigest()
        (self.addon / 'icon.png').touch()
        archive = builder.build()
        self.assertEqual(hashlib.sha256(archive.read_bytes()).hexdigest(), first)
        self.assertEqual(check_package(archive), self.version)

    def test_tag_mismatch_fails_before_building(self):
        with self.assertRaisesRegex(ValueError, 'Release tag must match'):
            builder.build('v' + self.version + '-wrong')
        self.assertFalse((self.root / 'dist').exists())

    def test_source_symlink_is_rejected(self):
        private = self.root / 'private.txt'
        private.write_text('PRIVATE_PACKAGE_FIXTURE')
        (self.addon / 'resources/lib/private_link.py').symlink_to(private)
        with self.assertRaisesRegex(ValueError, 'symlinks'):
            builder.build()

    def test_modified_checksum_is_rejected(self):
        archive = builder.build()
        archive.with_suffix('.zip.sha256').write_text('0' * 64 + '  ' + archive.name + '\n')
        with self.assertRaisesRegex(ValueError, 'checksum'):
            check_package(archive)

    def test_unexpected_profile_entry_is_rejected(self):
        archive = builder.build()
        with ZipFile(archive, 'a') as package:
            package.writestr('plugin.video.cda.client/userdata/settings.xml', '<private/>')
        with self.assertRaisesRegex(ValueError, 'Unexpected archive entry'):
            check_package(archive)

    def test_archive_version_must_match_release_tag(self):
        archive = builder.build()
        with self.assertRaisesRegex(ValueError, 'Release tag'):
            check_package(archive, 'v' + self.version + '-wrong')
