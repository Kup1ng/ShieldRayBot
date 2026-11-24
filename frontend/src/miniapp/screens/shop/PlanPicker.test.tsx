import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import "../../test/harness"; // unmounts rendered screens after every test
import { PlanPicker } from "./PlanPicker";
import type { Plan } from "./types";

const plan = (id: number, days: number, gb: number, name = `پلن ${id}`): Plan => ({ id, name, days, gb, is_trial: false, price: 10000 * id }) as Plan;

const section = (title: string) => screen.getByRole("heading", { name: title }).closest("section") as HTMLElement;

describe("plan picker on a small phone", () => {
  it("keeps up to three durations in the segment", () => {
    const plans = [plan(1, 30, 20), plan(2, 90, 20), plan(3, 180, 20)];
    render(<PlanPicker plans={plans} plan={plans[0]} onSelect={() => undefined} onNext={() => undefined} />);
    expect(section("انتخاب زمان سرویس").querySelector('[data-slot="segment"]')).toBeTruthy();
  });

  it("lists more than three durations as radio choices, and choosing one selects its first plan", async () => {
    const onSelect = vi.fn();
    const plans = [plan(1, 7, 20), plan(2, 15, 20), plan(3, 30, 20), plan(4, 90, 20), plan(5, 365, 20)];
    render(<PlanPicker plans={plans} plan={plans[2]} onSelect={onSelect} onNext={() => undefined} />);
    expect(section("انتخاب زمان سرویس").querySelector('[data-slot="segment"]')).toBeNull();
    const durations = within(section("انتخاب زمان سرویس")).getByRole("radiogroup");
    expect(within(durations).getAllByRole("radio")).toHaveLength(5);
    expect(within(durations).getByRole("radio", { name: "۱ ماه" })).toHaveProperty("checked", true);
    await userEvent.setup().click(within(durations).getByRole("radio", { name: "۳۶۵ روز" }));
    expect(onSelect).toHaveBeenCalledWith(5);
  });

  it("puts volumes in two columns, and in one when plans of the same volume are told apart by name", () => {
    const short = [plan(1, 30, 20), plan(2, 30, 50)];
    const { unmount } = render(<PlanPicker plans={short} plan={short[0]} onSelect={() => undefined} onNext={() => undefined} />);
    expect(within(section("انتخاب حجم سرویس")).getByRole("radiogroup").className).toContain("grid-cols-2");
    unmount();

    const named = [plan(1, 30, 20, "۲۰ گیگ اقتصادی"), plan(2, 30, 20, "۲۰ گیگ ویژه"), plan(3, 30, 50)];
    render(<PlanPicker plans={named} plan={named[0]} onSelect={() => undefined} onNext={() => undefined} />);
    const volumes = within(section("انتخاب حجم سرویس")).getByRole("radiogroup");
    expect(volumes.className).toContain("grid-cols-1");
    expect(within(volumes).getByRole("radio", { name: "۲۰ گیگ ویژه" })).toBeTruthy();
  });
});
