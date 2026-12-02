"""Marketing & loyalty navigation exposes exactly the sections a role may open."""

from __future__ import annotations

import unittest

from fastapi import HTTPException

from app.api.catalog_discounts import authorized_scope
from app.api.customer_features import feature_scope
from app.api.loyalty_pages import _shop_scope
from app.services.funnel_access import funnel_shop_scope
from app.services.gift_codes import gift_code_scope
from app.services.authz import authz_from_staff, can_shop
from app.api.shop_broadcast_pages import shop_broadcast_scope
from app.services.marketing_nav import (
    BROADCAST,
    CHANNELS,
    group_message_page,
    CAMPAIGNS,
    CASHBACK,
    CLUB,
    CLUB_TRANSACTIONS,
    DISCOUNT_RULES,
    DISCOUNTS,
    FUNNEL,
    GIFT_CODES,
    RANDOM_DISCOUNTS,
    SHOP_BROADCAST,
    TRIAL_USERS,
    marketing_groups,
    marketing_hub_sections,
    marketing_sections,
)
from app.services.panel_nav import build_sidebar, viewer_from_context

OWNER = {
    "role": "admin",
    "permissions": [],
    "web_owner": True,
}
LEGACY_ADMIN = {"role": "admin", "permissions": []}


def _reseller(permissions: list[str], shop_id: int | None = 5) -> dict:
    return {"role": "reseller", "permissions": permissions, "bot_user_id": shop_id}


PROFILES = [
    OWNER,
    LEGACY_ADMIN,
    _reseller(["campaigns"]),
    _reseller(["loyalty"]),
    _reseller(["loyalty", "campaigns"]),
    _reseller(["catalog_discounts"]),
    _reseller(["catalog_discounts"], shop_id=None),
    _reseller(["plans"]),
    _reseller(["payments"]),
    _reseller(["orders"], shop_id=None),
    _reseller(["campaigns"], shop_id=None),
    _reseller([]),
    {"role": "pg_staff", "permissions": ["loyalty", "campaigns"]},
]


def _campaigns_route_allows(staff: dict) -> bool:
    try:
        feature_scope(staff, "campaigns")
    except HTTPException:
        return False
    return True


def _gift_codes_route_allows(staff: dict) -> bool:
    try:
        gift_code_scope(staff)
    except PermissionError:
        return False
    return True


def _funnel_route_allows(staff: dict) -> bool:
    try:
        funnel_shop_scope(staff)
    except PermissionError:
        return False
    return True


def _discounts_route_allows(staff: dict) -> bool:
    try:
        authorized_scope(staff)
    except HTTPException:
        return False
    return True


def _loyalty_route_allows(staff: dict) -> bool:
    """``GET /loyalty``: ``require_perm("loyalty")`` then a resolvable shop scope."""
    if not can_shop(authz_from_staff(staff), "loyalty"):
        return False
    try:
        _shop_scope(staff)
    except ValueError:
        return False
    return True


def _keys(staff: dict | None) -> list[str]:
    return [section.key for section in marketing_sections(staff)]


class MarketingSectionVisibilityTests(unittest.TestCase):
    def test_unauthenticated_sees_nothing(self):
        self.assertEqual(marketing_sections(None), ())
        self.assertEqual(marketing_sections({}), ())

    def test_owner_sees_every_section_in_order(self):
        self.assertEqual(
            _keys(OWNER),
            [CLUB, CLUB_TRANSACTIONS, DISCOUNTS, DISCOUNT_RULES, RANDOM_DISCOUNTS, GIFT_CODES, CASHBACK, CAMPAIGNS, TRIAL_USERS,
             FUNNEL, BROADCAST, CHANNELS],
        )

    def test_legacy_admin_without_owner_principal_gets_no_tenant_sections(self):
        self.assertEqual(marketing_sections(LEGACY_ADMIN), ())

    def test_reseller_sees_only_the_features_granted_to_them(self):
        self.assertEqual(
            _keys(_reseller(["loyalty", "campaigns"])),
            [CLUB, CLUB_TRANSACTIONS, CAMPAIGNS],
        )
        # Group messages need their own permission; campaigns alone do not open them.
        self.assertEqual(_keys(_reseller(["campaigns"])), [CAMPAIGNS])
        self.assertEqual(_keys(_reseller(["loyalty"])), [CLUB, CLUB_TRANSACTIONS])

    def test_discounts_follow_their_own_permission(self):
        self.assertEqual(_keys(_reseller(["catalog_discounts"])), [DISCOUNTS])
        self.assertNotIn(DISCOUNTS, _keys(_reseller(["loyalty", "campaigns"])))
        self.assertEqual(_keys(_reseller(["catalog_discounts"], shop_id=None)), [])

    def test_funnel_follows_the_orders_or_payments_permission(self):
        self.assertEqual(_keys(_reseller(["payments"])), [FUNNEL])
        self.assertEqual(_keys(_reseller(["orders"])), [FUNNEL])
        self.assertEqual(_keys(_reseller(["orders", "gift_codes"])), [GIFT_CODES, FUNNEL])
        self.assertEqual(_keys(_reseller(["orders"], shop_id=None)), [])
        self.assertNotIn(FUNNEL, _keys(_reseller(["plans", "loyalty"])))

    def test_gift_codes_follow_the_gift_codes_permission(self):
        self.assertEqual(_keys(_reseller(["gift_codes"])), [GIFT_CODES])
        self.assertNotIn(GIFT_CODES, _keys(_reseller(["plans"])))
        self.assertNotIn(GIFT_CODES, _keys(_reseller(["orders"])))
        self.assertEqual(_keys(_reseller(["gift_codes"], shop_id=None)), [])
        self.assertNotIn(GIFT_CODES, _keys(_reseller(["loyalty", "campaigns"])))

    def test_reseller_never_sees_owner_broadcast(self):
        every_perm = ["loyalty", "campaigns", "broadcast", "shop_settings", "dashboard"]
        self.assertNotIn(BROADCAST, _keys(_reseller(every_perm)))

    def test_reseller_sees_shop_broadcast_only_with_broadcast_permission(self):
        self.assertEqual(_keys(_reseller(["broadcast"])), [SHOP_BROADCAST])
        self.assertNotIn(SHOP_BROADCAST, _keys(_reseller(["campaigns"])))
        self.assertNotIn(SHOP_BROADCAST, _keys(_reseller(["shop_settings"])))
        self.assertEqual(_keys(_reseller(["broadcast"], shop_id=None)), [])

    def test_owner_does_not_see_shop_broadcast_tab(self):
        self.assertNotIn(SHOP_BROADCAST, _keys(OWNER))

    def test_reseller_without_feature_permission_sees_nothing(self):
        self.assertEqual(_keys(_reseller(["dashboard", "tickets"])), [])

    def test_campaigns_hidden_when_reseller_has_no_shop(self):
        self.assertEqual(_keys(_reseller(["campaigns"], shop_id=None)), [])
        self.assertEqual(_keys(_reseller(["campaigns"], shop_id=0)), [])

    def test_pg_staff_sees_nothing(self):
        staff = {"role": "pg_staff", "permissions": ["loyalty", "campaigns"]}
        self.assertEqual(marketing_sections(staff), ())

    def test_forged_owner_flag_on_a_reseller_grants_nothing(self):
        staff = _reseller([])
        staff["web_owner"] = True
        staff["is_owner"] = True
        self.assertEqual(marketing_sections(staff), ())

    def test_visibility_matches_the_route_guards(self):
        for staff in PROFILES + [_reseller(["broadcast"]), _reseller(["broadcast"], shop_id=None)]:
            with self.subTest(staff=staff):
                self.assertEqual(CAMPAIGNS in _keys(staff), _campaigns_route_allows(staff))
                self.assertEqual(DISCOUNTS in _keys(staff), _discounts_route_allows(staff))
                self.assertEqual(GIFT_CODES in _keys(staff), _gift_codes_route_allows(staff))
                self.assertEqual(FUNNEL in _keys(staff), _funnel_route_allows(staff))
                self.assertEqual(CLUB in _keys(staff), _loyalty_route_allows(staff))
                self.assertEqual(CLUB_TRANSACTIONS in _keys(staff), _loyalty_route_allows(staff))
                self.assertEqual(SHOP_BROADCAST in _keys(staff), _shop_broadcast_route_allows(staff))


def _shop_broadcast_route_allows(staff: dict) -> bool:
    try:
        shop_broadcast_scope(staff)
    except HTTPException:
        return False
    return True


class MarketingGroupsTests(unittest.TestCase):
    def test_eight_pages_become_five_topics(self):
        groups = marketing_groups(marketing_sections(OWNER))
        self.assertEqual([g.label for g in groups],
                         ["باشگاه مشتریان", "تخفیف و کد هدیه", "کاربران تست", "رفتار کاربر", "کانال‌ها"])
        keys = [s.key for g in groups for s in g.sections]
        # Group messages (and the campaigns merged into them) have their own sidebar entry, not a list row.
        expected = [s.key for s in marketing_sections(OWNER) if s.key not in (BROADCAST, SHOP_BROADCAST, CAMPAIGNS)]
        self.assertEqual(sorted(keys), sorted(expected))

    def test_campaigns_are_listed_only_for_staff_without_group_messages(self):
        alone = marketing_groups(marketing_sections(_reseller(["campaigns"])))
        self.assertEqual([s.key for g in alone for s in g.sections], [CAMPAIGNS])
        with_group_messages = marketing_groups(marketing_sections(_reseller(["campaigns", "broadcast"])))
        self.assertNotIn(CAMPAIGNS, [s.key for g in with_group_messages for s in g.sections])

    def test_a_topic_without_allowed_pages_is_left_out(self):
        groups = marketing_groups(marketing_sections(_reseller(["campaigns", "loyalty"])))
        self.assertNotIn("تخفیف و کد هدیه", [g.label for g in groups])

    def test_missing_sections_give_an_empty_list(self):
        self.assertEqual(marketing_hub_sections(()), ())


def _hub_hrefs(staff: dict) -> list[str]:
    return [row.href for group in marketing_hub_sections(marketing_sections(staff)) for row in group.rows]


def _has_sidebar_entry(staff: dict) -> bool:
    viewer = viewer_from_context(staff, is_owner=staff is OWNER, marketing_sections=marketing_sections(staff))
    return any(item.key == "marketing" for section in build_sidebar(viewer, path="/home") for item in section.items)


class MarketingNavSidebarAndListTests(unittest.TestCase):
    """The sidebar entry and the list rows follow the role."""

    def test_owner_gets_sidebar_entry_and_the_list(self):
        self.assertTrue(_has_sidebar_entry(OWNER))
        # Group messages have their own sidebar entry, so the marketing list leaves them out.
        self.assertNotIn("/broadcast", _hub_hrefs(OWNER))

    def test_reseller_with_campaigns_only_finds_campaigns_in_the_marketing_list(self):
        # Group messages need «broadcast»; campaigns alone stay under marketing.
        staff = _reseller(["campaigns"])
        hrefs = _hub_hrefs(staff)
        self.assertIn("/campaigns", hrefs)
        self.assertNotIn("/broadcast", hrefs)
        self.assertFalse([href for href in hrefs if href.startswith("/loyalty")])
        self.assertNotIn("/shop-broadcast", [s.href for s in marketing_sections(staff)])

    def test_reseller_without_marketing_permissions_gets_no_entry(self):
        staff = _reseller(["dashboard"])
        self.assertFalse(_has_sidebar_entry(staff))
        self.assertEqual(_hub_hrefs(staff), [])

    def test_discounts_keep_their_sidebar_entry_without_the_owner_broadcast(self):
        staff = _reseller(["catalog_discounts", "loyalty"])
        self.assertTrue(_has_sidebar_entry(staff))
        self.assertNotIn("/broadcast", _hub_hrefs(staff))


if __name__ == "__main__":
    unittest.main()
