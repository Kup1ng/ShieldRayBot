"""v4.0.5 — plans unify, delete wallet warn, neutral row-actions."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class NeutralRowActionsTests(unittest.TestCase):
    def test_css_neutralizes_ops_except_danger_warn(self):
        css = (ROOT / "app/web/static/panel.css").read_text(encoding="utf-8")
        self.assertIn(".row-actions-menu .btn:not(.btn-danger):not(.btn-warn)", css)


class VersionTests(unittest.TestCase):
    def test_version_files_match(self):
        from app.version import __version__

        file_ver = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        self.assertEqual(__version__, file_ver)
        self.assertRegex(__version__, r"^\d+\.\d+\.\d+$")


if __name__ == "__main__":
    unittest.main()
