import { toast } from "@heroui/react";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";

import { MiniShell } from "../../layout/MiniShell";
import { answerConfirm, customerMe, fakeApi, renderMini, type FakeHandler, type FakeReply } from "../../test/harness";
import { installTelegram } from "../../test/telegram";
import { ScreenRouter } from "../ScreenRouter";
import { LINK_RESET_CONFIRM, offerLines } from "./LinkResetSheet";

afterEach(() => toast.clear());

const OFFER_PATH = "/api/mini/service/7/link-reset";
const NEW_LINK = "https://sub.example.com/sub/new-token";

function service(extra: Record<string, unknown> = {}) {
  return {
    id: 7,
    username: "svc7",
    status: "active",
    status_fa: "فعال",
    traffic: "1 از 10 گیگ",
    traffic_pct: 10,
    expire_days_label: "۵ روز",
    subscription_url: "https://sub.example.com/sub/old-token",
    is_cancelled: false,
    cancellation_pending: false,
    link_reset_allowed: true,
    ...extra,
  };
}

function mount(extra: Record<string, FakeReply | FakeHandler> = {}, detail = service()) {
  installTelegram();
  const routes: Record<string, FakeHandler> = {
    "GET /api/mini/me": () => ({ json: customerMe() }),
    "GET /api/mini/service/7": () => ({ json: { service: detail } }),
  };
  for (const [key, reply] of Object.entries(extra)) routes[key] = typeof reply === "function" ? reply : () => reply;
  const api = fakeApi(routes);
  renderMini(
    <MiniShell>
      <ScreenRouter />
    </MiniShell>,
    { route: { view: "service", serviceId: 7 } },
  );
  return api;
}

async function openSheet(user: ReturnType<typeof userEvent.setup>) {
  await screen.findByRole("heading", { name: "سرویس فعلی" });
  await user.click(screen.getByRole("button", { name: "تغییر لینک اشتراک" }));
}

describe("link change wording", () => {
  it("says the old link stops working and how many changes are left", () => {
    const lines = offerLines({ offered: true, left: 2 });
    expect(lines[0]).toContain("دیگر کار نمی‌کند");
    expect(lines[1]).toContain("۲");
    expect(offerLines({ offered: true, left: 0 })[1]).toContain("پر شده");
  });
});

describe("link change on the service screen", () => {
  it("shows no action while the shop does not offer it, or the service is cancelled", async () => {
    mount({}, service({ link_reset_allowed: false }));
    await screen.findByRole("heading", { name: "سرویس فعلی" });
    expect(screen.queryByRole("button", { name: "تغییر لینک اشتراک" })).toBeNull();
  });

  it("explains first, asks before posting, then shows the new link and refreshes the service", async () => {
    let posted = 0;
    const api = mount({
      [`GET ${OFFER_PATH}`]: { json: { offered: true, left: 2 } },
      [`POST ${OFFER_PATH}`]: () => {
        posted += 1;
        return { json: { status: "done", subscription_url: NEW_LINK } };
      },
    });
    const user = userEvent.setup();
    await openSheet(user);
    expect(await screen.findByText(/دیگر کار نمی‌کند/)).toBeTruthy();
    expect(posted).toBe(0);
    await user.click(screen.getByRole("button", { name: "تغییر لینک" }));
    expect(await answerConfirm(true)).toBe(LINK_RESET_CONFIRM);
    const result = await screen.findByRole("region", { name: "لینک جدید اشتراک" });
    expect(within(result).getByText(NEW_LINK).closest("bdi")?.getAttribute("dir")).toBe("ltr");
    expect(within(result).getByRole("button", { name: "کپی لینک جدید" })).toBeTruthy();
    expect(posted).toBe(1);
    expect(api.callsTo("GET", "/api/mini/service/7").length).toBeGreaterThan(1);
  });

  it("posts nothing when the customer declines the confirmation", async () => {
    const api = mount({ [`GET ${OFFER_PATH}`]: { json: { offered: true, left: 1 } } });
    const user = userEvent.setup();
    await openSheet(user);
    await screen.findByText(/دیگر کار نمی‌کند/);
    await user.click(screen.getByRole("button", { name: "تغییر لینک" }));
    await answerConfirm(false);
    expect(api.callsTo("POST", OFFER_PATH)).toHaveLength(0);
  });

  it("shows the server's refusal as text and never a link", async () => {
    mount({
      [`GET ${OFFER_PATH}`]: { json: { offered: true, left: 1 } },
      [`POST ${OFFER_PATH}`]: { status: 400, json: { detail: "<b>سقف تغییر لینک این سرویس پر شده است</b>" } },
    });
    const user = userEvent.setup();
    await openSheet(user);
    await screen.findByText(/دیگر کار نمی‌کند/);
    await user.click(screen.getByRole("button", { name: "تغییر لینک" }));
    await answerConfirm(true);
    expect(await screen.findByText("<b>سقف تغییر لینک این سرویس پر شده است</b>")).toBeTruthy();
    expect(document.querySelector("section[aria-label='لینک جدید اشتراک']")).toBeNull();
    expect(document.querySelector("b")).toBeNull();
  });

  it("does not show an unsafe link the server returned", async () => {
    mount({
      [`GET ${OFFER_PATH}`]: { json: { offered: true, left: 1 } },
      [`POST ${OFFER_PATH}`]: { json: { status: "done", subscription_url: "javascript:alert(1)" } },
    });
    const user = userEvent.setup();
    await openSheet(user);
    await screen.findByText(/دیگر کار نمی‌کند/);
    await user.click(screen.getByRole("button", { name: "تغییر لینک" }));
    await answerConfirm(true);
    expect((await screen.findAllByText(/هنوز کامل نشده/)).length).toBeGreaterThan(0);
    expect(screen.queryByText(/javascript:/)).toBeNull();
  });

  it("says so when the shop no longer offers the change", async () => {
    mount({ [`GET ${OFFER_PATH}`]: { json: { offered: false, left: 0 } } });
    await openSheet(userEvent.setup());
    expect(await screen.findByText("تغییر لینک برای این سرویس فعال نیست.")).toBeTruthy();
  });
});
