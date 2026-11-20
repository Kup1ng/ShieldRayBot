"""Legacy /security/username keeps the same Owner collision guards as /security/credentials."""

from __future__ import annotations

import unittest
from pathlib import Path


class LegacyUsernameRouteParityTests(unittest.TestCase):
    def test_legacy_route_still_registered(self):
        src = Path("app/api/security.py").read_text(encoding="utf-8")
        self.assertIn('@app.post("/security/username")', src)
        self.assertIn("async def security_change_username_legacy", src)

    def test_legacy_owner_checks_username_collisions(self):
        src = Path("app/api/security.py").read_text(encoding="utf-8")
        legacy = src[
            src.find("async def security_change_username_legacy") : src.find(
                "async def security_change_password_legacy"
            )
        ]
        self.assertIn("PgStaffAccess", legacy)
        self.assertIn("این نام کاربری قبلاً برای یک نماینده گرفته شده", legacy)
        self.assertIn(
            "این نام کاربری قبلاً برای دسترسی وب ادمین پاسارگارد گرفته شده",
            legacy,
        )


if __name__ == "__main__":
    unittest.main()
