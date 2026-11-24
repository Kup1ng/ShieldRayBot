import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { customerMe, fakeApi, renderMini } from "../../test/harness";
import "../../test/telegram";
import { HomeScreen } from "../home/HomeScreen";

const HOSTILE = "<img src=x onerror=alert(1)>";

const adminMe = () =>
  customerMe({
    persona: "admin",
    commerce_allowed: false,
    nav: [
      { id: "home", label: "داشبورد" },
      { id: "ops", label: "میانبرها" },
    ],
    brand: { name: "Nova" },
    customer: { wallet: 0, wallet_pay_enabled: false, qr_enabled: false, commerce_allowed: false, home: { service_count: 0 } },
  });

const ops = (canReview: boolean) => ({
  stats: { pending: 4, tickets: 2, revenue: 5 },
  can_review: canReview,
  panel_base: "https://panel.example.com",
  panel_links: [
    { id: "finance", label: "مالی", path: "/finance" },
    { id: "tickets", label: HOSTILE, path: "/tickets" },
  ],
});

async function mount(canReview: boolean) {
  fakeApi({ "GET /api/mini/ops": () => ({ json: ops(canReview) }) });
  renderMini(<HomeScreen />, { me: adminMe() });
  await screen.findByText("درآمد پلتفرم");
}

const button = (name: string | RegExp) => screen.queryByRole("button", { name });

describe("staff shortcuts", () => {
  it("count receipts on in-app review and open tickets on the panel tile, receipts only once", async () => {
    await mount(true);
    expect(button("رسیدها، ۴ مورد")).not.toBeNull();
    expect(button(`${HOSTILE}، ۲ مورد`)).not.toBeNull();
    expect(button("مالی")).not.toBeNull();
  });

  it("count receipts on the finance tile when the account may not review them in the app", async () => {
    await mount(false);
    expect(button(/^رسیدها($|،)/)).toBeNull();
    expect(button("مالی، ۴ مورد")).not.toBeNull();
  });

  it("give a tile a short name where the sidebar's label would take two lines", async () => {
    fakeApi({
      "GET /api/mini/ops": () => ({
        json: {
          ...ops(true),
          panel_links: [
            { id: "dashboard", label: "نمای کلی فروشگاه", path: "/dashboard" },
            { id: "users", label: "کاربران ربات", path: "/users" },
            { id: "shop", label: "تنظیمات فروشگاه", path: "/shop-settings" },
          ],
        },
      }),
    });
    renderMini(<HomeScreen />, { me: adminMe() });
    await screen.findByText("درآمد پلتفرم");
    expect(["نمای کلی", "کاربران", "تنظیمات"].map((name) => button(name) !== null)).toEqual([true, true, true]);
    expect(screen.getByText("رسیدهای معلق")).toBeTruthy();
  });

  it("show the revenue alone at its size, with the unit named after the label", async () => {
    fakeApi({ "GET /api/mini/ops": () => ({ json: { ...ops(true), stats: { ...ops(true).stats, revenue: 375301100 } } }) });
    renderMini(<HomeScreen />, { me: adminMe() });
    const label = await screen.findByText("درآمد پلتفرم");
    expect(label.nextElementSibling?.textContent).toBe("(تومان)");
    const figure = screen.getByText("۳۷۵,۳۰۱,۱۰۰");
    expect(figure.closest("p")?.textContent).toBe("۳۷۵,۳۰۱,۱۰۰");
    expect(figure.closest("p")?.className).toContain("whitespace-nowrap");
  });

  it("render panel link labels as text and offer no commerce shortcuts", async () => {
    await mount(true);
    expect(document.querySelector("img[onerror]")).toBeNull();
    expect(screen.getByText(HOSTILE)).toBeTruthy();
    expect(button("شارژ کیف پول")).toBeNull();
    expect(button("خرید سرویس")).toBeNull();
  });

  it("titles the dashboard with the platform name", async () => {
    await mount(true);
    expect(screen.getByText("داشبورد Nova")).toBeTruthy();
  });
});
