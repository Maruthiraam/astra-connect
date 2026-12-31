"""Credential setup uses terminal input, an ignored file and exclusive creation."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from tools import configure_sarvam


class TestCredentialSetup(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.fake_script = self.root / 'tools/configure_sarvam.py'

    def run_setup(self, key='fixture-local-only', ignored=True, tty=True):
        with patch.object(configure_sarvam, '__file__', str(self.fake_script)), \
             patch.object(configure_sarvam.subprocess, 'run', return_value=Mock(returncode=0 if ignored else 1)), \
             patch.object(configure_sarvam.sys.stdin, 'isatty', return_value=tty), \
             patch.object(configure_sarvam.getpass, 'getpass', return_value=key), \
             patch('builtins.input', return_value=''), patch('builtins.print'):
            configure_sarvam.main()

    def test_hidden_entry_creates_owner_only_file(self):
        self.run_setup()
        target = self.root / '.env'
        self.assertEqual(target.stat().st_mode & 0o777, 0o600)
        self.assertEqual(target.read_text(), 'SARVAM_API_KEY=fixture-local-only\n')

    def test_existing_file_and_symlink_are_preserved(self):
        target = self.root / '.env'
        target.write_text('existing configuration')
        with self.assertRaises(SystemExit):
            self.run_setup()
        self.assertEqual(target.read_text(), 'existing configuration')
        target.unlink()
        target.symlink_to(self.root / 'missing')
        with self.assertRaises(SystemExit):
            self.run_setup()
        self.assertFalse((self.root / 'missing').exists())

    def test_nonignored_or_noninteractive_setup_is_rejected(self):
        for args in ({'ignored': False}, {'tty': False}):
            with self.subTest(args=args), self.assertRaises(SystemExit):
                self.run_setup(**args)
            self.assertFalse((self.root / '.env').exists())

    def test_invalid_key_writes_nothing(self):
        for key in ('', 'has spaces', 'newline\nkey', 'nonasciié', 'control\x7f'):
            with self.subTest(key=key), self.assertRaises(SystemExit):
                self.run_setup(key=key)
            self.assertFalse((self.root / '.env').exists())
