"""Offline unit tests."""
from pathlib import Path
import sys
import unittest
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from contextlib import redirect_stdout
import hashlib
from io import StringIO
import subprocess

import sweep_audit


class SweepAuditTests(unittest.TestCase):
    def test_hash_reads_multiple_chunks(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "payload.bin"
            data = b"x" * (1024 * 1024) + b"tail"
            path.write_bytes(data)
            self.assertEqual(sweep_audit.sha256_file(str(path)), hashlib.sha256(data).hexdigest())

    def test_dir_size_recurses_and_honors_cap(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "nested").mkdir()
            (root / "first").write_bytes(b"a" * 3)
            (root / "nested/second").write_bytes(b"b" * 3)
            self.assertEqual(sweep_audit.dir_size_fast(directory), (6, False))
            self.assertEqual(sweep_audit.dir_size_fast(directory, max_files=1), (3, True))
            self.assertEqual(sweep_audit.dir_size_fast(str(root / "missing")), (0, False))

    def test_duplicate_scan_checks_full_content_and_skips_caches(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = b"a" * 262144
            for name, tail in (("real_a.bin", b"a"), ("real_b.bin", b"a"), ("same_prefix.bin", b"b"),
                               ("node_modules/ignored.bin", b"a")):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data + tail)
            output = StringIO()
            with redirect_stdout(output):
                sweep_audit.audit_dups([directory], 0)
            text = output.getvalue()
            self.assertIn("real_a.bin", text)
            self.assertIn("real_b.bin", text)
            self.assertNotIn("same_prefix.bin", text)
            self.assertNotIn("ignored.bin", text)
            self.assertEqual((root / "real_a.bin").read_bytes(), data + b"a")

    def test_help_without_system_audit(self):
        result = subprocess.run([sys.executable, "-B", sweep_audit.__file__, "--help"],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--mode", result.stdout)
        self.assertIn("--min-dup-mb", result.stdout)
