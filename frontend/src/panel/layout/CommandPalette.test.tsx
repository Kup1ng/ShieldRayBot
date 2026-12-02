import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const get = vi.fn();

vi.mock("../core/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../core/api")>();
  return { ...actual, panelGet: (path: string, options?: { signal?: AbortSignal }) => get(path, options) };
});

import { PanelSearch } from "./CommandPalette";
import { RECENT_STORAGE_KEY, type PaletteHit } from "./paletteHits";

const MESSAGES: PaletteHit = { label: "متن‌ها", where: "تنظیمات ربات › متن‌ها", href: "/settings?tab=messages" };
const PLANS: PaletteHit = { label: "پلن‌ها", where: "فروشگاه › پلن‌ها", href: "/plans" };

const assign = vi.fn();

beforeEach(() => {
  get.mockReset();
  assign.mockReset();
  window.localStorage.clear();
  vi.stubGlobal("location", { ...window.location, assign });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function answer(...results: unknown[]) {
  return Promise.resolve({ results });
}

async function openWithShortcut() {
  const user = userEvent.setup();
  render(<PanelSearch />);
  await user.keyboard("{Control>}k{/Control}");
  const box = await screen.findByRole("searchbox", { name: "جستجو در پنل" });
  await waitFor(() => expect(document.activeElement).toBe(box));
  return { user, box };
}

describe("command palette", () => {
  it("opens with Ctrl+K, closes with Escape and gives focus back to the search button", async () => {
    const { user } = await openWithShortcut();
    expect(screen.getByRole("dialog", { name: "جستجو در پنل" })).toBeTruthy();
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole("button", { name: "جستجو" })));
  });

  it("opens from the button and with Cmd+K", async () => {
    const user = userEvent.setup();
    render(<PanelSearch />);
    await user.click(screen.getByRole("button", { name: "جستجو" }));
    expect(await screen.findByRole("searchbox")).toBeTruthy();
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await user.keyboard("{Meta>}k{/Meta}");
    expect(await screen.findByRole("searchbox")).toBeTruthy();
  });

  it("opens with a slash only when focus is not in a text field", async () => {
    const user = userEvent.setup();
    render(
      <>
        <input aria-label="نام" />
        <PanelSearch />
      </>,
    );
    await user.click(screen.getByLabelText("نام"));
    await user.keyboard("/");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect((screen.getByLabelText("نام") as HTMLInputElement).value).toBe("/");
    (document.activeElement as HTMLElement).blur();
    await user.keyboard("/");
    expect(await screen.findByRole("searchbox")).toBeTruthy();
  });

  it("shows a hint for an empty input and does not query", async () => {
    await openWithShortcut();
    expect(screen.getByText("نام یک صفحه یا تنظیم را بنویسید.")).toBeTruthy();
    expect(get).not.toHaveBeenCalled();
  });

  it("waits for a pause in typing, then queries once with the text cut to 60 characters", async () => {
    get.mockReturnValue(answer());
    const { user } = await openWithShortcut();
    await user.keyboard("ب".repeat(70));
    expect(get).not.toHaveBeenCalled();
    expect(screen.getByText("در حال جستجو…")).toBeTruthy();
    await waitFor(() => expect(get).toHaveBeenCalledTimes(1));
    expect(get.mock.calls[0][0]).toBe(`/panel-search?q=${encodeURIComponent("ب".repeat(60))}`);
    expect(await screen.findByText("چیزی پیدا نشد")).toBeTruthy();
  });

  it("encodes the text it sends", async () => {
    get.mockReturnValue(answer());
    const { user } = await openWithShortcut();
    await user.keyboard("a&b=c d");
    await waitFor(() => expect(get).toHaveBeenCalledTimes(1));
    expect(get.mock.calls[0][0]).toBe("/panel-search?q=a%26b%3Dc%20d");
  });

  it("shows each result's name with its place under it", async () => {
    get.mockReturnValue(answer(MESSAGES, PLANS));
    const { user } = await openWithShortcut();
    await user.keyboard("متن");
    await screen.findByText("تنظیمات ربات › متن‌ها");
    const list = screen.getByRole("menu");
    expect(within(list).getAllByRole("menuitem")).toHaveLength(2);
    expect(within(list).getByText("متن‌ها")).toBeTruthy();
    expect(within(list).getByText("تنظیمات ربات › متن‌ها")).toBeTruthy();
  });

  it("goes to the first result on Enter and closes", async () => {
    get.mockReturnValue(answer(MESSAGES, PLANS));
    const { user } = await openWithShortcut();
    await user.keyboard("متن");
    await screen.findByText("تنظیمات ربات › متن‌ها");
    await user.keyboard("{Enter}");
    expect(assign).toHaveBeenCalledWith("/settings?tab=messages");
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });

  it("goes to the clicked result", async () => {
    get.mockReturnValue(answer(MESSAGES, PLANS));
    const { user } = await openWithShortcut();
    await user.keyboard("پلن");
    await user.click(await screen.findByText("فروشگاه › پلن‌ها"));
    expect(assign).toHaveBeenCalledTimes(1);
    expect(assign).toHaveBeenCalledWith("/plans");
  });

  it("drops results that leave the site and shows the rest", async () => {
    get.mockReturnValue(
      answer(
        { label: "بیرونی", where: "x", href: "https://evil.example" },
        { label: "پروتکل", where: "x", href: "//evil.example/path" },
        { label: "اسلش", where: "x", href: "/\\evil.example" },
        { label: "تب", where: "x", href: "/\t/evil.example" },
        { label: "اسکریپت", where: "x", href: "javascript:alert(1)" },
        { label: "ناقص", href: "/ok" },
        PLANS,
      ),
    );
    const { user } = await openWithShortcut();
    await user.keyboard("x");
    await screen.findByText("فروشگاه › پلن‌ها");
    const list = screen.getByRole("menu");
    const items = within(list).getAllByRole("menuitem");
    expect(items).toHaveLength(1);
    expect(items[0].textContent).toContain("فروشگاه › پلن‌ها");
    for (const dropped of ["بیرونی", "پروتکل", "اسلش", "تب", "اسکریپت", "ناقص"]) expect(screen.queryByText(dropped)).toBeNull();
  });

  it("shows the server's text as text, never as markup", async () => {
    get.mockReturnValue(answer({ label: "<img src=x onerror=alert(1)>", where: "<b>جا</b>", href: "/x" }));
    const { user } = await openWithShortcut();
    await user.keyboard("x");
    expect(await screen.findByText("<img src=x onerror=alert(1)>")).toBeTruthy();
    expect(document.querySelector("img")).toBeNull();
    expect(document.querySelector("b")).toBeNull();
  });

  it("never lets a slow older answer replace a newer one", async () => {
    const pending = new Map<string, (value: unknown) => void>();
    get.mockImplementation(
      (path: string) =>
        new Promise((resolve) => {
          pending.set(path, resolve);
        }),
    );
    const { user } = await openWithShortcut();
    await user.keyboard("a");
    await waitFor(() => expect(get).toHaveBeenCalledTimes(1));
    await user.keyboard("b");
    await waitFor(() => expect(get).toHaveBeenCalledTimes(2));
    expect(get.mock.calls[0][1].signal.aborted).toBe(true);
    expect(get.mock.calls[1][1].signal.aborted).toBe(false);

    pending.get("/panel-search?q=ab")?.({ results: [PLANS] });
    expect(await screen.findByText("فروشگاه › پلن‌ها")).toBeTruthy();
    pending.get("/panel-search?q=a")?.({ results: [MESSAGES] });
    await new Promise((resolve) => setTimeout(resolve, 30));
    expect(screen.queryByText("تنظیمات ربات › متن‌ها")).toBeNull();
    expect(screen.getByText("فروشگاه › پلن‌ها")).toBeTruthy();
  });

  it("shows an error inside the dialog and searches again on retry", async () => {
    get.mockRejectedValueOnce(new Error("down")).mockReturnValueOnce(answer(PLANS));
    const { user } = await openWithShortcut();
    await user.keyboard("پلن");
    expect(await screen.findByText("جستجو انجام نشد؛ دوباره تلاش کنید.")).toBeTruthy();
    expect(screen.getByRole("dialog")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "تلاش دوباره" }));
    expect(await screen.findByText("فروشگاه › پلن‌ها")).toBeTruthy();
    expect(get).toHaveBeenCalledTimes(2);
  });

  it("remembers the chosen result and shows it as recent next time", async () => {
    get.mockReturnValue(answer(MESSAGES, PLANS));
    const { user } = await openWithShortcut();
    await user.keyboard("پلن");
    await user.click(await screen.findByText("فروشگاه › پلن‌ها"));
    expect(JSON.parse(window.localStorage.getItem(RECENT_STORAGE_KEY) ?? "[]")).toEqual([PLANS]);

    await user.keyboard("{Control>}k{/Control}");
    await screen.findByRole("searchbox");
    expect(await screen.findByText("اخیر")).toBeTruthy();
    expect(screen.getByText("فروشگاه › پلن‌ها")).toBeTruthy();
    await user.click(screen.getByText("فروشگاه › پلن‌ها"));
    expect(assign).toHaveBeenLastCalledWith("/plans");
  });

  it("keeps at most five recent results, newest first and each page once", async () => {
    const hits = Array.from({ length: 7 }, (_, i) => ({ label: `صفحه ${i}`, where: "جا", href: `/p${i}` }));
    const user = userEvent.setup();
    render(<PanelSearch />);
    for (const hit of [...hits, hits[3]]) {
      get.mockReturnValue(answer(hit));
      await user.keyboard("{Control>}k{/Control}");
      await user.keyboard("x");
      await user.click(await screen.findByText(hit.label));
      await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    }
    const stored = JSON.parse(window.localStorage.getItem(RECENT_STORAGE_KEY) ?? "[]") as PaletteHit[];
    expect(stored.map((hit) => hit.href)).toEqual(["/p3", "/p6", "/p5", "/p4", "/p2"]);
  });

  it("ignores stored recents that are broken or leave the site", async () => {
    for (const stored of [
      "not json",
      "{}",
      JSON.stringify([{ label: "x" }, 5, null, { label: "بیرونی", where: "x", href: "https://evil.example" }, { label: "اسلش", where: "x", href: "//evil.example" }]),
    ]) {
      window.localStorage.setItem(RECENT_STORAGE_KEY, stored);
      const { unmount } = render(<PanelSearch />);
      const user = userEvent.setup();
      await user.keyboard("{Control>}k{/Control}");
      await screen.findByRole("searchbox");
      expect(screen.queryByText("اخیر")).toBeNull();
      expect(screen.getByText("نام یک صفحه یا تنظیم را بنویسید.")).toBeTruthy();
      await user.keyboard("{Escape}");
      await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
      unmount();
    }
  });

  it("keeps the valid recents when some stored entries are broken", async () => {
    window.localStorage.setItem(RECENT_STORAGE_KEY, JSON.stringify([{ label: "x" }, PLANS]));
    await openWithShortcut();
    expect(await screen.findByText("اخیر")).toBeTruthy();
    expect(screen.getByText("فروشگاه › پلن‌ها")).toBeTruthy();
  });

  it("works when storage is unavailable", async () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    get.mockReturnValue(answer(PLANS));
    const { user } = await openWithShortcut();
    await user.keyboard("پلن");
    await user.click(await screen.findByText("فروشگاه › پلن‌ها"));
    expect(assign).toHaveBeenCalledWith("/plans");
    vi.restoreAllMocks();
  });
});
