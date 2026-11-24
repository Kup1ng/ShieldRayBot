import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, describe, expect, it } from "vitest";

import { TextInput } from "./Fields";
import { PasswordInput } from "./PasswordInput";

afterEach(cleanup);

function Harness({ initial = "" }: { initial?: string }) {
  const [value, setValue] = useState(initial);
  return <PasswordInput label="رمز" help="رمز فعلی" value={value} onChange={setValue} />;
}

const input = () => document.querySelector("input") as HTMLInputElement;

describe("password input", () => {
  it("starts hidden and the eye shows and hides the text, telling its state", async () => {
    render(<Harness initial="Secret#12" />);
    expect(input().type).toBe("password");
    const user = userEvent.setup();
    const show = screen.getByRole("button", { name: "نمایش رمز" });
    expect(show.getAttribute("aria-pressed")).toBe("false");
    await user.click(show);
    expect(input().type).toBe("text");
    expect(input().value).toBe("Secret#12");
    const hide = screen.getByRole("button", { name: "مخفی کردن رمز" });
    expect(hide.getAttribute("aria-pressed")).toBe("true");
    await user.click(hide);
    expect(input().type).toBe("password");
  });

  it("is left to right with the eye at the right end and room kept for it", () => {
    render(<Harness />);
    expect(input().getAttribute("dir")).toBe("ltr");
    expect(input().className).toContain("pe-11");
    const wrap = input().parentElement as HTMLElement;
    expect(wrap.getAttribute("dir")).toBe("ltr");
    const eye = screen.getByRole("button", { name: "نمایش رمز" });
    expect(wrap.contains(eye)).toBe(true);
    expect(eye.className).toContain("end-1");
  });

  it("keeps the password exactly as typed, digits included", async () => {
    render(<Harness />);
    await userEvent.type(input(), "۱۲۳abc");
    expect(input().value).toBe("۱۲۳abc");
  });

  it("is what TextInput draws for type password", () => {
    render(<TextInput label="رمز" type="password" value="" onChange={() => undefined} />);
    expect(screen.getByRole("button", { name: "نمایش رمز" })).toBeTruthy();
    expect(input().getAttribute("dir")).toBe("ltr");
  });
});
