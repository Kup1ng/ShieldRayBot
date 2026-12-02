import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { InboxData } from "./types";

const get = vi.fn();
const refresh = vi.fn(async () => undefined);

vi.mock("../../core/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../core/api")>();
  return { ...actual, panelGet: (path: string) => get(path) };
});
vi.mock("../../core/session", () => ({ usePanelSession: () => ({ session: { alerts: { inbox: true, inbox_count: 3 } }, refresh }) }));
vi.mock("../../layout/PanelShell", () => ({ PanelShell: ({ children }: { children: React.ReactNode }) => <>{children}</> }));

import { InboxPage } from "./InboxPage";

const DATA: InboxData = {
  has_items: true,
  hidden_count: 0,
  update: null,
  ticket_alert: null,
  shop_maintenance: true,
  customer_alerts_off: null,
  action_center: { has_items: false, entries: [], pending: 0, tickets: 0 },
};

beforeEach(() => {
  get.mockReset();
  refresh.mockClear();
  get.mockResolvedValue(DATA);
});

afterEach(cleanup);

describe("inbox page", () => {
  it("brings the header badge in step with the list it shows", async () => {
    render(<InboxPage />);
    expect(await screen.findByText("فروشگاه در حالت تعمیرات است")).toBeTruthy();
    expect(get).toHaveBeenCalledWith("/api/panel/inbox");
    await waitFor(() => expect(refresh).toHaveBeenCalledTimes(1));
  });

  it("leaves the badge alone while the list could not be read", async () => {
    get.mockRejectedValue(new Error("down"));
    render(<InboxPage />);
    await waitFor(() => expect(get).toHaveBeenCalled());
    expect(refresh).not.toHaveBeenCalled();
  });
});
