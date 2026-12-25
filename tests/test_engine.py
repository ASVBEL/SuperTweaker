#!/usr/bin/env python3
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "linux"))

import engine  # noqa: E402


class HostsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.hosts = Path(self.tmp.name) / "hosts"
        self.hosts.write_text(
            "127.0.0.1 localhost\n0.0.0.0 custom.microsoft.com\n",
            encoding="utf-8",
        )
        os.environ["SUPERTWEAKER_HOSTS"] = str(self.hosts)
        os.environ["SUPERTWEAKER_HOME"] = str(Path(self.tmp.name) / "data")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_marker_block_preserves_user_microsoft_line(self) -> None:
        engine.hosts_apply()
        text = self.hosts.read_text(encoding="utf-8")
        self.assertIn("custom.microsoft.com", text)
        self.assertIn(engine.HOSTS_START, text)
        engine.hosts_undo()
        text = self.hosts.read_text(encoding="utf-8")
        self.assertIn("custom.microsoft.com", text)
        self.assertNotIn(engine.HOSTS_START, text)

    def test_damaged_markers_raise(self) -> None:
        self.hosts.write_text(engine.HOSTS_START + "\n0.0.0.0 x\n", encoding="utf-8")
        with self.assertRaises(engine.EngineError):
            engine.hosts_apply()


class CatalogSmoke(unittest.TestCase):
    def test_linux_helper_rejects_unknown_id(self) -> None:
        result = engine.apply_tweak("not_a_real_tweak", "status")
        self.assertEqual(result["exitCode"], 2)


if __name__ == "__main__":
    unittest.main()
