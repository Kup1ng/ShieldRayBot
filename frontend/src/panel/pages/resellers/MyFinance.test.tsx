import { toast } from "@heroui/react";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppToastProvider } from "@/components/feedback/AppToast";

const get = vi.fn();
const action = vi.fn();
const json = vi.fn();
const ask = vi.fn();

vi.mock("../../core/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../core/api")>();
  return {
    ...actual,
    panelGet: (path: string) => get(path),
    panelAction: (path: string, fields: unknown) => action(path, fields),
    panelJson: (path: string, body: unknown) => json(path, body),
  };
});
vi.mock("../../core/confirm", () => ({ confirm: (message: string, options: unknown) => ask(message, options) }));
vi.mock("../../layout/PanelShell", () => ({ PanelShell: ({ children }: { children: React.ReactNode }) => <>{children}</> }));

import { PanelError } from "../../core/api";
import { MyWalletPage, amountError, receiptError } from "./MyWalletPage";
import type { WalletData } from "./myFinanceTypes";

const KEY = "a".repeat(32);
const CARD = { key: "card", label: "کارت به کارت", needs_receipt: true, choices: [] };

function wallet(patch: Partial<WalletData> = {}): WalletData {
  return {
    balance: 150000,
    options: { methods: [CARD], presets: [50000], min_amount: 1000, max_amount: 50000000, bot_only: false },
    recent: [{ id: 40, amount: 50000, method: "card", status: "pending", status_fa: "منتظر رسید", waiting_receipt: true, created_at: null }],
    request_key: KEY,
    ...patch,
  };
}

beforeEach(() => {
  get.mockReset();
  action.mockReset();
  json.mockReset();
  ask.mockReset();
  ask.mockResolvedValue(true);
  action.mockResolvedValue({ ok: true, message: "" });
});

afterEach(() => {
  cleanup();
  toast.clear();
  window.history.replaceState(null, "", "/");
});

function mount(page: React.ReactNode) {
  return render(
    <>
      <AppToastProvider />
      {page}
    </>,
  );
}

describe("page header", () => {
  it("names the page «کیف پول من» with no package tab strip", async () => {
    get.mockResolvedValue(wallet());
    mount(<MyWalletPage />);
    expect(await screen.findByRole("heading", { name: "کیف پول من" })).toBeTruthy();
    expect(screen.queryByRole("navigation", { name: "اشتراک من" })).toBeNull();
  });
});

describe("validation helpers", () => {
  const bounds = { min_amount: 1000, max_amount: 5000000 };

  it("names the allowed range when the amount is outside it", () => {
    expect(amountError("", bounds)).toContain("۱٬۰۰۰ تومان");
    expect(amountError("999", bounds)).not.toBeNull();
    expect(amountError("5000001", bounds)).not.toBeNull();
    expect(amountError("1.5", bounds)).not.toBeNull();
    expect(amountError("50000", bounds)).toBeNull();
  });

  it("accepts only a JPG or PNG photo under 8 MB", () => {
    expect(receiptError({ type: "image/jpeg", size: 1000 })).toBeNull();
    expect(receiptError({ type: "image/png", size: 8 * 1024 * 1024 })).toBeNull();
    expect(receiptError({ type: "application/pdf", size: 1000 })).not.toBeNull();
    expect(receiptError({ type: "image/jpeg", size: 8 * 1024 * 1024 + 1 })).not.toBeNull();
  });
});

describe("wallet page", () => {
  it("shows the balance", async () => {
    get.mockResolvedValue(wallet());
    mount(<MyWalletPage />);
    expect(await screen.findByText("موجودی کیف پول")).toBeTruthy();
    expect(get).toHaveBeenCalledWith("/api/panel/my-subscription/wallet");
  });

  it("tells the owner to top up in the bot when no method is enabled on the web", async () => {
    get.mockResolvedValue(wallet({ options: { methods: [], presets: [], min_amount: 1000, max_amount: 50000000, bot_only: true } }));
    mount(<MyWalletPage />);
    expect(await screen.findByText("روش پرداختی برای شارژ از وب‌پنل فعال نیست؛ از ربات شارژ کنید.")).toBeTruthy();
  });

  it("starts a top-up with the form's key and shows the instructions once", async () => {
    const user = userEvent.setup();
    get.mockResolvedValue(wallet({ recent: [] }));
    json.mockResolvedValue({ ok: true, message: "پرداخت ایجاد شد", topup: { payment_id: 7, method: "card", amount: 50000, needs_receipt: true, card_number: "6037-0000", card_holder: "علی" } });
    mount(<MyWalletPage />);
    await user.type(await screen.findByRole("textbox", { name: /^مبلغ/ }), "50,000");
    await user.click(screen.getByRole("button", { name: "ادامهٔ پرداخت" }));
    await waitFor(() => expect(json).toHaveBeenCalledTimes(1));
    expect(json).toHaveBeenCalledWith("/my-subscription/wallet/topup", { amount: "50000", method: "card", dest_id: "", request_key: KEY });
    expect(await screen.findByText("6037-0000")).toBeTruthy();
    expect(screen.getByText(/به نام علی/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "ارسال رسید" })).toBeTruthy();
  });

  it("resends a refused top-up with the same key, so it can never start twice", async () => {
    const user = userEvent.setup();
    get.mockResolvedValue(wallet({ recent: [] }));
    json.mockRejectedValueOnce(new PanelError("چند شارژ پرداخت‌نشده دارید", 400)).mockResolvedValue({ ok: true, message: "", topup: undefined });
    mount(<MyWalletPage />);
    await user.type(await screen.findByRole("textbox", { name: /^مبلغ/ }), "50000");
    await user.click(screen.getByRole("button", { name: "ادامهٔ پرداخت" }));
    expect(await screen.findByText("چند شارژ پرداخت‌نشده دارید")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "ادامهٔ پرداخت" }));
    await waitFor(() => expect(json).toHaveBeenCalledTimes(2));
    const keys = json.mock.calls.map((call) => (call[1] as { request_key: string }).request_key);
    expect(keys).toEqual([KEY, KEY]);
  });

  it("does not post an amount outside the allowed range", async () => {
    const user = userEvent.setup();
    get.mockResolvedValue(wallet());
    mount(<MyWalletPage />);
    await user.type(await screen.findByRole("textbox", { name: /^مبلغ/ }), "5");
    await user.click(screen.getByRole("button", { name: "ادامهٔ پرداخت" }));
    expect(await screen.findByText(/مبلغ شارژ باید بین/)).toBeTruthy();
    expect(json).not.toHaveBeenCalled();
  });

  it("sends a receipt photo for a top-up that waits for one", async () => {
    const user = userEvent.setup();
    get.mockResolvedValue(wallet());
    mount(<MyWalletPage />);
    const input = await screen.findByLabelText("تصویر رسید شارژ ۴۰");
    await user.upload(input, new File([new Uint8Array([0xff, 0xd8, 0xff])], "r.jpg", { type: "image/jpeg" }));
    await waitFor(() => expect(action).toHaveBeenCalledTimes(1));
    const [path, form] = action.mock.calls[0] as [string, FormData];
    expect(path).toBe("/my-subscription/wallet/topup/40/receipt");
    expect((form.get("receipt") as File).name).toBe("r.jpg");
  });

  it("keeps the payment instructions open until the receipt is accepted", async () => {
    const user = userEvent.setup();
    get.mockResolvedValue(wallet({ recent: [] }));
    json.mockResolvedValue({ ok: true, message: "", topup: { payment_id: 7, method: "card", amount: 50000, needs_receipt: true, card_number: "6037-0000" } });
    action.mockResolvedValueOnce({ ok: false, message: "این تصویر قبلاً ثبت شده است" }).mockResolvedValue({ ok: true, message: "" });
    mount(<MyWalletPage />);
    await user.type(await screen.findByRole("textbox", { name: /^مبلغ/ }), "50000");
    await user.click(screen.getByRole("button", { name: "ادامهٔ پرداخت" }));
    const input = await screen.findByLabelText("تصویر رسید شارژ ۷");
    const photo = () => new File([new Uint8Array([0xff, 0xd8, 0xff])], "r.jpg", { type: "image/jpeg" });
    await user.upload(input, photo());
    await waitFor(() => expect(action).toHaveBeenCalledTimes(1));
    expect(screen.getByText("6037-0000")).toBeTruthy();
    await user.upload(input, photo());
    await waitFor(() => expect(screen.queryByText("6037-0000")).toBeNull());
  });

  it("refuses a receipt that is not a JPG or PNG before posting", async () => {
    const user = userEvent.setup({ applyAccept: false });
    get.mockResolvedValue(wallet());
    mount(<MyWalletPage />);
    const input = await screen.findByLabelText("تصویر رسید شارژ ۴۰");
    await user.upload(input, new File(["%PDF"], "r.pdf", { type: "application/pdf" }));
    expect(await screen.findByText("فقط تصویر JPG یا PNG رسید را بفرستید")).toBeTruthy();
    expect(action).not.toHaveBeenCalled();
  });

  it("checks a gateway payment by its settlement", async () => {
    const user = userEvent.setup();
    get.mockResolvedValue(wallet({ recent: [] }));
    json.mockResolvedValue({ ok: true, message: "", topup: { payment_id: 9, method: "psp", amount: 20000, needs_receipt: false, checkout_url: "https://pay.example/c/1", settlement_id: 31 } });
    mount(<MyWalletPage />);
    await user.type(await screen.findByRole("textbox", { name: /^مبلغ/ }), "20000");
    await user.click(screen.getByRole("button", { name: "ادامهٔ پرداخت" }));
    const link = await screen.findByRole("link", { name: "رفتن به درگاه پرداخت" });
    expect(link.getAttribute("rel")).toContain("noopener");
    await user.click(screen.getByRole("button", { name: "بررسی پرداخت" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/my-subscription/wallet/check", { settlement_id: 31 }));
  });

  it("never turns a non-web gateway address into a link", async () => {
    const user = userEvent.setup();
    get.mockResolvedValue(wallet({ recent: [] }));
    json.mockResolvedValue({ ok: true, message: "", topup: { payment_id: 9, method: "gateway", amount: 20000, needs_receipt: true, gateway_name: "درگاه", gateway_link: "javascript:alert(1)" } });
    mount(<MyWalletPage />);
    await user.type(await screen.findByRole("textbox", { name: /^مبلغ/ }), "20000");
    await user.click(screen.getByRole("button", { name: "ادامهٔ پرداخت" }));
    await screen.findByText("شارژ شمارهٔ ۹");
    expect(screen.queryByRole("link", { name: /پرداخت در/ })).toBeNull();
  });
});
