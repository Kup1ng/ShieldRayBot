import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { pageData } from "../marketing/groupMessage/testData";
import { ButtonEditor } from "./ButtonEditor";
import type { ButtonEditorData, ButtonRow } from "./types";

beforeEach(() => changed.mockClear());
afterEach(cleanup);

const row = (key: number, label: string, patch: Partial<ButtonRow> = {}): ButtonRow => ({ key, target: "shop", label, url: "", style: "", plan: "", ...patch });

const changed = vi.fn<(rows: ButtonRow[]) => void>();
const latest = () => changed.mock.lastCall![0];

function Harness({ data, start }: { data: ButtonEditorData; start: ButtonRow[] }) {
  const [rows, setRows] = useState(start);
  return (
    <ButtonEditor
      data={data}
      rows={rows}
      onChange={(next) => {
        changed(next);
        setRows(next);
      }}
    />
  );
}

const labels = () => screen.getAllByRole("textbox", { name: /^متن دکمهٔ/ }).map((box) => (box as HTMLInputElement).value);

async function openMenu(user: ReturnType<typeof userEvent.setup>, number: string) {
  await user.click(screen.getByRole("button", { name: `عملیات دکمهٔ ${number}` }));
}

describe("the button editor", () => {
  it("moves a button up or down from its menu, and offers no move past either end", async () => {
    const user = userEvent.setup();
    render(<Harness data={pageData()} start={[row(1, "الف"), row(2, "ب"), row(3, "ج")]} />);
    await openMenu(user, "۱");
    expect(screen.queryByRole("menuitem", { name: "انتقال به بالا" })).toBeNull();
    await user.click(await screen.findByRole("menuitem", { name: "انتقال به پایین" }));
    expect(labels()).toEqual(["ب", "الف", "ج"]);
    await openMenu(user, "۳");
    expect(screen.queryByRole("menuitem", { name: "انتقال به پایین" })).toBeNull();
    await user.click(await screen.findByRole("menuitem", { name: "انتقال به بالا" }));
    expect(labels()).toEqual(["ب", "ج", "الف"]);
  });

  it("deletes one button and leaves the others in order", async () => {
    const user = userEvent.setup();
    render(<Harness data={pageData()} start={[row(1, "الف"), row(2, "ب"), row(3, "ج")]} />);
    await openMenu(user, "۲");
    await user.click(await screen.findByRole("menuitem", { name: "حذف دکمه" }));
    expect(labels()).toEqual(["الف", "ج"]);
    expect(latest().map((item) => item.key)).toEqual([1, 3]);
  });

  it("groups the targets under the bot's headings and asks for a plan on a plan button", async () => {
    const user = userEvent.setup();
    render(<Harness data={pageData()} start={[row(1, "")]} />);
    await user.click(screen.getByRole("button", { name: /مقصد دکمهٔ ۱/ }));
    expect(await screen.findByText("حساب")).toBeTruthy();
    expect(screen.getByText("سایر")).toBeTruthy();
    await user.click(screen.getByRole("option", { name: "یک پلن مشخص" }));
    await user.click(await screen.findByRole("button", { name: /پلن دکمهٔ ۱/ }));
    await user.click(await screen.findByRole("option", { name: "ماهانه" }));
    expect(latest()[0]).toMatchObject({ target: "plan", plan: "11" });
  });

  it("uses the target's name as the placeholder of an empty label", () => {
    render(<Harness data={pageData()} start={[row(1, "", { target: "wallet" })]} />);
    expect(screen.getByRole("textbox", { name: "متن دکمهٔ ۱" }).getAttribute("placeholder")).toBe("کیف پول");
  });

  it("limits the label and the link to what the server accepts and keeps the link left to right", () => {
    render(<Harness data={pageData()} start={[row(1, "", { target: "link", url: "https://example.com" })]} />);
    expect(screen.getByRole("textbox", { name: "متن دکمهٔ ۱" }).getAttribute("maxlength")).toBe("40");
    const link = screen.getByRole("textbox", { name: "نشانی لینک دکمهٔ ۱" });
    expect(link.getAttribute("maxlength")).toBe("256");
    expect(link.getAttribute("dir")).toBe("ltr");
  });

  it("shows a hostile saved-set name as text", () => {
    const hostile = '<img src=x onerror="alert(1)">';
    const data = pageData({ button_presets: [{ id: 1, name: hostile, buttons: [] }] });
    const { container } = render(<Harness data={data} start={[]} />);
    expect(screen.getByRole("button", { name: hostile })).toBeTruthy();
    expect(container.querySelector("img")).toBeNull();
  });

  it("says the message has no buttons yet and offers the first one", async () => {
    const user = userEvent.setup();
    render(<Harness data={pageData({ button_presets: [] })} start={[]} />);
    expect(screen.getByText("بدون دکمه؛ پیام فقط متن دارد.")).toBeTruthy();
    expect(screen.queryByRole("group", { name: "قالب‌های ذخیره‌شده" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "افزودن دکمه" }));
    expect(latest()).toHaveLength(1);
  });
});
