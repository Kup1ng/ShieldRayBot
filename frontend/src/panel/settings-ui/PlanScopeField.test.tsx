import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { PlanScopeField, parseScope, serializeScope } from "./PlanScopeField";

const OPTIONS = [
  { value: "2", label: "ماهانه" },
  { value: "10", label: "سه‌ماهه" },
];

describe("plan scope value", () => {
  it("reads all, a list, and junk", () => {
    expect(parseScope("all")).toEqual({ all: true, ids: [] });
    expect(parseScope("10, 2,x,")).toEqual({ all: false, ids: ["10", "2"] });
    expect(parseScope("")).toEqual({ all: false, ids: [] });
  });

  it("writes ids in number order without repeats", () => {
    expect(serializeScope(false, ["10", "2", "2"])).toBe("2,10");
    expect(serializeScope(true, ["2"])).toBe("all");
  });
});

describe("PlanScopeField", () => {
  it("hides the list for all plans and drops plans the shop no longer sells", () => {
    const onChange = vi.fn();
    const { rerender } = render(<PlanScopeField label="پلن‌ها" value="all" options={OPTIONS} onChange={onChange} />);
    expect(screen.queryByText("ماهانه")).toBeNull();
    rerender(<PlanScopeField label="پلن‌ها" value="2,99" options={OPTIONS} onChange={onChange} />);
    fireEvent.click(screen.getByText("سه‌ماهه"));
    expect(onChange).toHaveBeenLastCalledWith("2,10");
  });
});
