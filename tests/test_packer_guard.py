import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
from packer_guard import guarded_run, RAW_FALLBACK

class GuardTests(unittest.TestCase):
    def run_fixture(self, code, timeout=5):
        with tempfile.TemporaryDirectory() as directory:
            return guarded_run([sys.executable, '-c', code], directory, directory, lambda x: None, timeout)
    def test_clean(self):
        self.assertEqual(self.run_fixture('print("created files")'), 0)
    def test_warning_not_hidden_by_success(self):
        with self.assertRaisesRegex(RuntimeError, 'serialization errors'):
            self.run_fixture('import sys; print("Failed to parse export 24: Unversioned properties cannot be serialized without valid mappings", file=sys.stderr); print("SUCCESS")')
    def test_exact_mapping_fallback_is_review_not_generic_error(self):
        self.assertEqual(self.run_fixture('import sys; print("[UAssetAPI] Failed to parse export 24: Unversioned properties cannot be serialized without valid mappings", file=sys.stderr)'), 0)
    def test_other_errors_remain_critical(self):
        with self.assertRaisesRegex(RuntimeError, "serialization errors"):
            self.run_fixture('import sys; print("ERROR: conversion failed", file=sys.stderr)')
    def test_timeout(self):
        with self.assertRaisesRegex(RuntimeError, 'timed out'):
            self.run_fixture('import time; time.sleep(10)', 0.2)
    def test_exit_error(self):
        with self.assertRaisesRegex(RuntimeError, 'code 2'):
            self.run_fixture('raise SystemExit(2)')
if __name__ == '__main__': unittest.main()
