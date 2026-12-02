import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import "../../test/harness"; // unmounts rendered screens after every test
import { PlanPicker } from "./PlanPicker";
import type { Plan } from "./types";

const plan = (id: number, days: number, gb: number, name = `پلن ${id}`): Plan => ({ id, name, days, gb, is_trial: false, price: 10000 * id }) as Plan;

const section = (title: string) => screen.getByRole("heading", { name: title }).closest("section") as HTMLElement;

describe("plan picker", () => {
  it("offers the durations (one month and unlimited time) in the same segment as the service type", () => {
    const plans = [plan(1, 30, 20), plan(2, 0, 20)];
    render(<PlanPicker plans={plans} plan={plans[0]} onSelect={() => undefined} onNext={() => undefined} />);
    const durations = section("انتخاب زمان سرویس");
    expect(durations.querySelector('[data-slot="segment"]')).toBeTruthy();
    expect(durations.textContent).toContain("۱ ماه");
  });

  it("names each volume by its size only, two per row, even when plans share a size", () => {
    const plans = [plan(1, 30, 30, "۳۰ گیگ یک‌ماهه"), plan(2, 30, 50, "۵۰ گیگ یک‌ماهه"), plan(3, 30, 30, "۳۰ گیگ ویژه")];
    render(<PlanPicker plans={plans} plan={plans[0]} onSelect={() => undefined} onNext={() => undefined} />);
    const volumes = within(section("انتخاب حجم سرویس")).getByRole("radiogroup");
    expect(volumes.className).toContain("grid-cols-2");
    expect(within(volumes).getAllByRole("radio").map((radio) => radio.closest("label")?.textContent)).toEqual(["۳۰ گیگ", "۳۰ گیگ", "۵۰ گیگ"]);
    expect(volumes.textContent).not.toContain("یک‌ماهه");
  });

  it("lists the volumes smallest first and unlimited last, whatever the catalog order", () => {
    const unlimited = { ...plan(4, 30, 0), gb: null } as unknown as Plan;
    const plans = [plan(1, 30, 500), unlimited, plan(2, 30, 15), plan(3, 30, 1000)];
    render(<PlanPicker plans={plans} plan={plans[0]} onSelect={() => undefined} onNext={() => undefined} />);
    const volumes = within(section("انتخاب حجم سرویس")).getByRole("radiogroup");
    expect(within(volumes).getAllByRole("radio").map((radio) => radio.closest("label")?.textContent)).toEqual([
      "۱۵ گیگ",
      "۵۰۰ گیگ",
      "۱,۰۰۰ گیگ",
      "نامحدود",
    ]);
  });
});
