"""Sidebar as each kind of staff member sees it, for tests that check menu rules."""

from __future__ import annotations

from app.services.panel_nav import NavViewer, build_sidebar

def sidebar(
    role: str = "admin",
    *,
    perms: tuple[str, ...] = (),
    owner: bool = False,
    marketing: tuple[str, ...] = (),
    tools: tuple[tuple[str, str], ...] = (),
    path: str = "/home",
    tab: str = "",
) -> dict[str, list[tuple[str, str]]]:
    """``{section key: [(label, href), ...]}`` in display order."""
    viewer = NavViewer(
        role=role,
        perms=frozenset(perms),
        is_owner=owner,
        marketing_hrefs=marketing,
        tool_links=tools,
    )
    return {s.key: [(i.label, i.href) for i in s.items] for s in build_sidebar(viewer, path=path, tab=tab)}


def owner_sidebar(**kw) -> dict[str, list[tuple[str, str]]]:
    return sidebar(owner=True, marketing=("/loyalty?tab=overview",), tools=(("پاکسازی سرویس‌ها", "/service-cleanup"),), **kw)


def labels(section: list[tuple[str, str]]) -> list[str]:
    return [label for label, _ in section]


def hrefs(section: list[tuple[str, str]]) -> list[str]:
    return [href for _, href in section]
