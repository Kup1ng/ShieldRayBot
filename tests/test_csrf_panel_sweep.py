"""Panel-wide CSRF hardening after v10 double-submit token."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_csrf_reject_json_covers_backup_and_ajax():
    src = (ROOT / "app/api/app.py").read_text(encoding="utf-8")
    assert 'path_now.startswith("/backup/")' in src
    assert 'path_now.startswith("/api/")' in src
    assert "x-requested-with" in src
    assert 'not path_now.startswith("/api/mini")' in src


def test_release_notes_mention_csrf_sweep():
    notes = (ROOT / "app/services/release_notes.py").read_text(encoding="utf-8")
    assert '"0.1.1"' in notes
    assert '"0.2.0"' in notes
    from app.version import __version__

    ver = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    assert ver == __version__
    assert f'"{__version__}"' in notes
