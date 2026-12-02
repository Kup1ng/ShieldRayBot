import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ListField } from "./ListField";
import type { ListKind } from "./logic";

afterEach(cleanup);

function Harness({ kind, initial, onValue }: { kind: ListKind; initial: string; onValue: (value: string) => void }) {
  const [value, setValue] = useState(initial);
  return (
    <ListField
      label="فهرست"
      kind={kind}
      value={value}
      onChange={(next) => {
        setValue(next);
        onValue(next);
      }}
    />
  );
}

describe("ListField", () => {
  it("lists Telegram ids in Persian digits and stores the typed one with English digits", async () => {
    const seen = vi.fn();
    render(<Harness kind="telegram" initial="123,456" onValue={seen} />);
    const list = screen.getByRole("list", { name: "فهرست" });
    expect(within(list).getByText("۱۲۳")).toBeTruthy();
    expect(within(list).getByText("۴۵۶")).toBeTruthy();

    const box = screen.getByRole("textbox", { name: "مقدار جدید" }) as HTMLInputElement;
    await userEvent.type(box, "۷۸۹");
    expect(box.value).toBe("۷۸۹");
    await userEvent.click(screen.getByRole("button", { name: "افزودن" }));
    expect(seen).toHaveBeenLastCalledWith("123,456,789");
  });

  it("groups amounts for display and stores plain English digits", async () => {
    const seen = vi.fn();
    render(<Harness kind="money" initial="" onValue={seen} />);
    await userEvent.type(screen.getByRole("textbox", { name: "مقدار جدید" }), "۵۰٬۰۰۰");
    await userEvent.click(screen.getByRole("button", { name: "افزودن" }));
    expect(seen).toHaveBeenLastCalledWith("50000");
    expect(within(screen.getByRole("list", { name: "فهرست" })).getByText("۵۰٬۰۰۰")).toBeTruthy();
  });

  it("turns Persian digits typed in a text entry into English ones", async () => {
    const seen = vi.fn();
    render(<Harness kind="text" initial="" onValue={seen} />);
    await userEvent.type(screen.getByRole("textbox", { name: "مقدار جدید" }), "channel۱");
    await userEvent.click(screen.getByRole("button", { name: "افزودن" }));
    expect(seen).toHaveBeenLastCalledWith("channel1");
  });
});
