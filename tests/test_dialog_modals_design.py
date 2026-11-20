"""Shared dialogs in the design language keep every hook panel.js and the routes rely on."""

from __future__ import annotations

import unittest
from types import SimpleNamespace


from app.api.app import templates


def render_base() -> str:
    request = SimpleNamespace(query_params={}, url=SimpleNamespace(path="/home"), state=SimpleNamespace())
    return templates.env.get_template("base.html").render(
        request=request, app_version="t", staff={"role": "admin", "permissions": []},
        identity={"kind": "owner"}, is_owner=True, csrf_token="tok")


class ConfirmDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.html = render_base()

    def test_confirm_keeps_the_ids_the_script_fills(self) -> None:
        confirm = self.html.split('id="modal-confirm"', 1)[1].split('id="confirm-form"', 1)[1].split("</form>", 1)[0]
        for hook in ('id="confirm-message"', 'id="confirm-reason-slot"', 'id="confirm-submit"', 'name="csrf_token"'):
            self.assertIn(hook, confirm)
        self.assertIn('id="confirm-title"', self.html)

    def test_confirmations_open_as_short_sheets_without_a_caption(self) -> None:
        self.assertIn('class="ui-modal ds ds-dialog" id="modal-confirm"', self.html)
        self.assertIn('class="ui-modal ds ds-dialog" id="modal-inbox-dismiss"', self.html)
        head = self.html.split('id="modal-confirm"', 1)[1].split("</h2>", 1)[0]
        self.assertNotIn("modal-title-caption", head)

    def test_inbox_dismiss_still_posts_its_fields(self) -> None:
        form = self.html.split('id="form-inbox-dismiss"', 1)[1].split("</form>", 1)[0]
        for name in ("alert_key", "entity_id", "return_to", "mode", "csrf_token"):
            self.assertIn(f'name="{name}"', form)
        self.assertIn('id="inbox-dismiss-submit"', form)


if __name__ == "__main__":
    unittest.main()
