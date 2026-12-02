"""Failures that are tolerated are logged, and a translated error keeps its cause (AGENTS.md §6)."""

from __future__ import annotations

import importlib.util
import logging
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

from app.api import login_guard
from app.services import secret_box

HAS_FCNTL = importlib.util.find_spec("fcntl") is not None


class LoginLockWithoutFlockTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for name, value in (("DATA_DIR", Path(self.tmp.name)),
                            ("_LOGIN_LOCK_FILE", Path(self.tmp.name) / "login_lockouts.json")):
            patcher = patch.object(login_guard, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_a_filesystem_without_flock_still_counts_failures_and_says_so(self) -> None:
        # Without fcntl (Windows) the guard takes the same path as a filesystem that refuses the lock.
        no_lock = patch("fcntl.flock", side_effect=OSError("flock not supported")) if HAS_FCNTL else nullcontext()
        with no_lock, self.assertLogs(login_guard.logger, logging.WARNING) as logs:
            login_guard.login_fail("203.0.113.9")
        self.assertIn("lock unavailable", logs.output[0])
        self.assertTrue((Path(self.tmp.name) / "login_lockouts.json").is_file())


class DecryptSecretTests(unittest.TestCase):
    def test_a_secret_under_the_legacy_key_still_decrypts(self) -> None:
        current, legacy = secret_box._fernet_keys()[:2]
        token = secret_box._fernet(legacy).encrypt(b"panel-pass").decode("ascii")
        self.assertNotEqual(current, legacy)
        self.assertEqual(secret_box.decrypt_secret(token), "panel-pass")

    def test_a_token_no_key_opens_gives_none_and_a_warning(self) -> None:
        with self.assertLogs(secret_box.logger, logging.WARNING):
            self.assertIsNone(secret_box.decrypt_secret("gAAAAAnot-a-real-token"))
        with self.assertLogs(secret_box.logger, logging.WARNING):
            self.assertIsNone(secret_box.decrypt_secret("نامعتبر"))


if __name__ == "__main__":
    unittest.main()
