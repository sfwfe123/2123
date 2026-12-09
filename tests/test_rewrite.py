"""Byte-level guarantees of the rewrite engine."""
import tempfile
import unittest
from pathlib import Path

from workbuddy_unarmor.rewrite import (
    Op,
    patch_bytes,
    replace_span,
    sha256_bytes,
    write_atomic,
)


class ReplaceSpanTests(unittest.TestCase):
    def test_pads_when_body_is_shorter(self):
        raw = b"ABCXXXXXDEF"
        out, truncated = replace_span(raw, 3, 8, b"ab")
        self.assertFalse(truncated)
        self.assertEqual(len(out), len(raw))
        self.assertEqual(out, b"ABCab   DEF")

    def test_truncates_when_body_is_longer(self):
        raw = b"ABCXXXDEF"
        out, truncated = replace_span(raw, 3, 6, b"abcdefg")
        self.assertTrue(truncated)
        self.assertEqual(len(out), len(raw))
        self.assertEqual(out, b"ABCabcDEF")

    def test_exact_fit(self):
        out, truncated = replace_span(b"12345678", 2, 5, b"xyz")
        self.assertFalse(truncated)
        self.assertEqual(out, b"12xyz678")


class PatchBytesTests(unittest.TestCase):
    def test_replaces_and_preserves_length(self):
        raw = b"head ALPHA tail BETA end"
        ops = [
            Op("a", b"ALPHA", b"one", None),
            Op("b", b"BETA", b"2", None),
        ]
        out, result = patch_bytes(raw, ops)
        self.assertEqual(len(result.applied), 2)
        self.assertTrue(result.size_preserved)
        self.assertEqual(out, b"head one   tail 2    end")

    def test_ordered_right_to_left_keeps_offsets_valid(self):
        raw = b"AAA-----BBB"
        ops = [
            Op("first", b"AAA", b"zz", None),
            Op("second", b"BBB", b"y", None),
        ]
        out, result = patch_bytes(raw, ops)
        self.assertEqual(len(out), len(raw))
        self.assertEqual(result.applied, ["second", "first"])
        self.assertEqual(out, b"zz -----y  ")

    def test_marker_makes_it_idempotent(self):
        raw = b"head ALPHA tail"
        ops = [Op("a", b"ALPHA", b"one", b"[m]")]
        once, first = patch_bytes(raw, ops)
        twice, second = patch_bytes(once + b"[m]", ops)
        self.assertEqual(len(first.applied), 1)
        self.assertEqual(len(second.applied), 0)
        self.assertEqual(second.already, ["a"])
        self.assertEqual(twice, once + b"[m]")

    def test_missing_pattern_is_reported(self):
        out, result = patch_bytes(b"nothing here", [Op("x", b"ABSENT", b"y", None)])
        self.assertEqual(result.missing, ["x"])
        self.assertEqual(out, b"nothing here")


class WriteAtomicTests(unittest.TestCase):
    def test_writes_and_leaves_no_temp_files(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "f.bin"
            p.write_bytes(b"old")
            write_atomic(p, b"new-content")
            self.assertEqual(p.read_bytes(), b"new-content")
            self.assertEqual([q.name for q in Path(td).iterdir()], ["f.bin"])

    def test_sha256_helper_matches_hashlib(self):
        import hashlib
        self.assertEqual(sha256_bytes(b"abc"), hashlib.sha256(b"abc").hexdigest())


    def test_falls_back_when_rename_is_refused(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "locked.json"
            p.write_bytes(b"A" * 32)
            with mock.patch("workbuddy_unarmor.rewrite.os.replace", side_effect=PermissionError(13, "denied")):
                write_atomic(p, b"B" * 32)
            self.assertEqual(p.read_bytes(), b"B" * 32)

    def test_raises_when_size_differs_and_rename_refused(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "locked2.json"
            p.write_bytes(b"A" * 32)
            with mock.patch("workbuddy_unarmor.rewrite.os.replace", side_effect=PermissionError(13, "denied")):
                with self.assertRaises(PermissionError):
                    write_atomic(p, b"B" * 16)
            self.assertEqual(p.read_bytes(), b"A" * 32)

if __name__ == "__main__":
    unittest.main()