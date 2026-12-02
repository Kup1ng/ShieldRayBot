import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const action = vi.fn();
const ask = vi.fn();

vi.mock("../../core/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../core/api")>();
  return { ...actual, panelAction: (path: string, fields: unknown) => action(path, fields) };
});
vi.mock("../../core/confirm", () => ({ confirm: (message: string, options: unknown) => ask(message, options) }));

import { CreateUserDialog } from "./UserDialogs";

beforeEach(() => {
  action.mockReset();
  ask.mockReset();
  ask.mockResolvedValue(true);
  action.mockResolvedValue({ ok: true, message: "" });
});
afterEach(cleanup);

describe("create bot user dialog", () => {
  it("accepts a @username in the telegram id field and posts it as typed", async () => {
    const user = userEvent.setup();
    render(<CreateUserDialog open tags={[]} listReturn={{ filter: "all", q: "" }} onClose={() => undefined} onDone={() => undefined} />);
    await user.type(await screen.findByRole("textbox", { name: /آیدی عددی یا یوزرنیم تلگرام/ }), "@some_user");
    await user.click(screen.getByRole("button", { name: "ساخت کاربر" }));
    await waitFor(() => expect(action).toHaveBeenCalled());
    expect(action.mock.calls[0][0]).toBe("/users/create");
    expect(action.mock.calls[0][1]).toMatchObject({ telegram_id: "@some_user" });
  });
});
