"""Shop permission groups (13 suggested, one risky group) and the add-on pack price script."""

from __future__ import annotations

import subprocess
import unittest
from pathlib import Path

from app.services.resellers import DEFAULT_FEATURE_PERMS, FEATURE_PERMS, feature_perm_groups

ROOT = Path(__file__).resolve().parents[1]

RISKY = {"payment_void", "wallet_adjust", "loyalty_adjust", "orders_purge", "service_cleanup", "free_checkout"}


class FeaturePermGroupTests(unittest.TestCase):
    def test_every_permission_is_in_exactly_one_group(self) -> None:
        keys = [p.key for g in feature_perm_groups() for p in g.perms]
        self.assertEqual(sorted(keys), sorted(k for k, _ in FEATURE_PERMS))
        self.assertEqual(len(keys), len(set(keys)))

    def test_suggested_defaults_match_the_server_default(self) -> None:
        on = {p.key for g in feature_perm_groups() for p in g.perms if p.default}
        self.assertEqual(on, set(DEFAULT_FEATURE_PERMS.split(",")))
        # "plans" left with shop catalog management; the new "my_prices" starts off.
        self.assertEqual(len(on), 12)

    def test_money_and_purge_actions_are_one_risky_group_that_starts_off(self) -> None:
        risky = [g for g in feature_perm_groups() if g.risky]
        self.assertEqual(len(risky), 1)
        self.assertEqual({p.key for p in risky[0].perms}, RISKY)
        self.assertFalse(any(p.default for p in risky[0].perms))


@unittest.skipUnless(subprocess.run(["node", "--version"], capture_output=True).returncode == 0, "node not installed")
class PackPriceScriptTests(unittest.TestCase):
    def test_node_suite(self) -> None:
        result = subprocess.run(["node", str(ROOT / "tests" / "pack_rows.test.cjs")], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
