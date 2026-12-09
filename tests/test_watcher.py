"""The watcher must wait for a snapshot to stop growing."""
import tempfile
import unittest
from pathlib import Path

from workbuddy_unarmor.locations import discover
from workbuddy_unarmor.watcher import scan_once


class SettleTests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.root = Path(self._td.name)
        (self.root / "cache").mkdir()
        self.src = Path(__file__).parent / "fixtures" / "product-config.sample.json"
        self.target = self.root / "cache" / "acc-product-config-v3-1-a.json"
        self.target.write_bytes(self.src.read_bytes())
        self.loc = discover(root=self.root)

    def tearDown(self):
        self._td.cleanup()

    def test_first_sighting_only_records_state(self):
        seen = {}
        events = scan_once(self.loc, seen, settle=0.35, now=100.0)
        self.assertEqual(events, [])
        self.assertIn(b"You MUST refuse", self.target.read_bytes())

    def test_no_write_before_settle_window(self):
        seen = {}
        scan_once(self.loc, seen, settle=0.35, now=100.0)
        events = scan_once(self.loc, seen, settle=0.35, now=100.2)
        self.assertEqual(events, [])
        self.assertIn(b"You MUST refuse", self.target.read_bytes())

    def test_write_happens_once_settled(self):
        seen = {}
        before = self.target.read_bytes()
        scan_once(self.loc, seen, settle=0.35, now=100.0)
        events = scan_once(self.loc, seen, settle=0.35, now=100.5)
        self.assertEqual(len(events), 1, events)
        after = self.target.read_bytes()
        self.assertEqual(len(after), len(before))
        self.assertNotIn(b"You MUST refuse", after)
        self.assertIn(b"[wb5]", after)

    def test_growth_resets_the_window(self):
        seen = {}
        scan_once(self.loc, seen, settle=0.35, now=100.0)
        self.target.write_bytes(self.src.read_bytes() + b" ")
        events = scan_once(self.loc, seen, settle=0.35, now=100.4)
        self.assertEqual(events, [])
        self.assertIn(b"You MUST refuse", self.target.read_bytes())

    def test_no_double_rewrite(self):
        seen = {}
        scan_once(self.loc, seen, settle=0.35, now=100.0)
        scan_once(self.loc, seen, settle=0.35, now=100.5)
        events = scan_once(self.loc, seen, settle=0.35, now=101.0)
        self.assertEqual(events, [])


if __name__ == "__main__":
    unittest.main()