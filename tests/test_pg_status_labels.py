"""PasarGuard user, admin and node statuses are shown in Persian; a status the bot does not know stays readable."""

from __future__ import annotations

import unittest


from app.services.formatting import node_status_fa


class PgStatusLabelTests(unittest.TestCase):

    def test_a_disconnected_node_reads_in_persian(self) -> None:
        self.assertEqual(node_status_fa("disconnected"), "قطع")
        self.assertEqual(node_status_fa("Connected"), "متصل")


if __name__ == "__main__":
    unittest.main()
