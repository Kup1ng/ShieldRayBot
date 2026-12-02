import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ReceiptDialog } from "./Dialogs";

afterEach(cleanup);

const photo = () => screen.getByRole("img") as HTMLImageElement;

describe("receipt dialog", () => {
  it("shows one photo without stepping controls", () => {
    render(<ReceiptDialog paymentId={7} count={1} onClose={vi.fn()} />);
    expect(photo().getAttribute("src")).toBe("/payments/7/receipt");
    expect(screen.queryByRole("button", { name: "عکس بعدی" })).toBeNull();
  });

  it("steps through several photos with the position, stopping at both ends", async () => {
    const user = userEvent.setup();
    render(<ReceiptDialog paymentId={7} count={3} onClose={vi.fn()} />);
    expect(photo().getAttribute("src")).toBe("/payments/7/receipt?n=0");
    expect(screen.getByText("۱ از ۳")).toBeTruthy();
    expect((screen.getByRole("button", { name: "عکس قبلی" }) as HTMLButtonElement).disabled).toBe(true);
    await user.click(screen.getByRole("button", { name: "عکس بعدی" }));
    await user.click(screen.getByRole("button", { name: "عکس بعدی" }));
    expect(photo().getAttribute("src")).toBe("/payments/7/receipt?n=2");
    expect(screen.getByText("۳ از ۳")).toBeTruthy();
    expect((screen.getByRole("button", { name: "عکس بعدی" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("reports a photo that fails to load and still lets staff move to the next one", async () => {
    const user = userEvent.setup();
    render(<ReceiptDialog paymentId={7} count={2} onClose={vi.fn()} />);
    fireEvent.error(photo());
    expect(screen.getByRole("alert").textContent).toContain("دریافت رسید ممکن نشد");
    await user.click(screen.getByRole("button", { name: "عکس بعدی" }));
    expect(screen.queryByRole("alert")).toBeNull();
    expect(photo().getAttribute("src")).toBe("/payments/7/receipt?n=1");
  });
});
