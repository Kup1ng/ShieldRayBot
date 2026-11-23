import { toast } from "@heroui/react";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fakeApi, renderMini } from "../../test/harness";
import type { OrderPayment } from "./orderPay";
import { PaymentStages } from "./PaymentStages";
import { pollTiming } from "./usePaymentPoll";

const EXPIRED = "مهلت این پرداخت تمام شده است؛ اگر مبلغ را واریز کرده‌اید رسید را برای پشتیبانی بفرستید";
const PAYMENT: OrderPayment = {
  id: 31,
  amount: 200,
  method: "card",
  card_number: "6037997700001111",
  holder: "علی مرادی",
  needs_receipt: true,
};
const saved = { ...pollTiming };

beforeEach(() => {
  pollTiming.intervalMs = 20;
  pollTiming.limitMs = 400;
});

afterEach(() => {
  Object.assign(pollTiming, saved);
  toast.clear();
});

function mount(payment: OrderPayment, onRestart = vi.fn()) {
  renderMini(
    <PaymentStages
      payment={payment}
      orderId={90}
      methodLabel="کارت به کارت"
      onBack={vi.fn()}
      onRestart={onRestart}
      onOpenService={vi.fn()}
      onLeave={vi.fn()}
      onDelivered={vi.fn()}
    />,
    { route: { view: "shop" } },
  );
  return onRestart;
}

describe("card payment step", () => {
  it("shows the card without any countdown: the customer may transfer now and send the receipt later", async () => {
    mount(PAYMENT);
    expect(await screen.findByText("6037 9977 0000 1111")).toBeTruthy();
    expect(screen.queryByText(/فرصت دارید|تا ساعت/)).toBeNull();
  });

  it("a receipt sent after the deadline shows the expired state with a way to start again", async () => {
    const api = fakeApi({
      "POST /api/mini/order/payments/31/receipt": () => ({ status: 409, json: { detail: EXPIRED } }),
      "GET /api/mini/order/payments/31": () => ({
        json: { status: "expired", message: EXPIRED, order_id: 90, service_id: null, amount: 200, paid_at: null },
      }),
    });
    const onRestart = mount(PAYMENT);
    const user = userEvent.setup();
    const input = document.querySelector<HTMLInputElement>("input[type=file]");
    await user.upload(input as HTMLInputElement, new File(["x"], "receipt.png", { type: "image/png" }));
    await user.click(screen.getByRole("button", { name: "ثبت" }));
    const notice = await screen.findByRole("status", { name: "مهلت پرداخت تمام شد" });
    expect(notice.textContent).toContain(EXPIRED);
    expect(api.callsTo("POST", "/api/mini/order/payments/31/receipt")).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: "پرداخت دوباره" }));
    expect(onRestart).toHaveBeenCalledTimes(1);
  });

  it("a payment deleted with its unfinished order reads as expired, not as a lost receipt", async () => {
    fakeApi({
      "POST /api/mini/order/payments/31/receipt": () => ({ status: 404, json: { detail: "پرداخت پیدا نشد" } }),
      "GET /api/mini/order/payments/31": () => ({ status: 404, json: { detail: "پرداخت پیدا نشد" } }),
    });
    mount(PAYMENT);
    const user = userEvent.setup();
    const input = document.querySelector<HTMLInputElement>("input[type=file]");
    await user.upload(input as HTMLInputElement, new File(["x"], "receipt.png", { type: "image/png" }));
    await user.click(screen.getByRole("button", { name: "ثبت" }));
    expect(await screen.findByRole("status", { name: "مهلت پرداخت تمام شد" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "پرداخت دوباره" })).toBeTruthy();
  });
});
