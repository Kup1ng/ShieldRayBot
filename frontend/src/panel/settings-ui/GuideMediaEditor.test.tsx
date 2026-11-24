import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { FormEvent } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const ask = vi.fn();
vi.mock("../core/confirm", () => ({ confirm: (message: string, options: unknown) => ask(message, options) }));
vi.mock("../core/session", () => ({ usePanelSession: () => ({ session: { csrf_token: "token" }, refresh: vi.fn() }) }));

import { GuidesField } from "./GuidesField";
import type { GuideMediaItem } from "./types";

const HOSTILE = "<img src=x onerror=alert(1)>";
const NAME = (c: string, ext: string) => `${c.repeat(32)}.${ext}`;
const MEDIA: GuideMediaItem[] = [
  { id: "a1b2c3d4e5f6", kind: "photo", missing: false, preview: `/settings/guides/media/file/${NAME("a", "jpg")}`, from_bot: false, caption: "برنامه را باز کنید" },
  { id: "b1b2c3d4e5f6", kind: "video", missing: false, preview: `/settings/guides/media/file/${NAME("b", "mp4")}`, from_bot: false, caption: "" },
  { id: "c1b2c3d4e5f6", kind: "photo", missing: false, preview: null, from_bot: true, caption: HOSTILE },
  { id: "d1b2c3d4e5f6", kind: "photo", missing: true, preview: "https://evil.example/x.jpg", from_bot: false, caption: "" },
];
const GUIDES = JSON.stringify([{ id: "g1", title: "V2Box", body: "گام", audience: "user", sort: 0, enabled: true, deep_link: false, style: "primary", links: [] }]);

type Posted = { path: string; fields: Record<string, string> };
let posted: Posted[] = [];
let reply: (path: string, fields: Record<string, string>) => unknown = () => ({ ok: true, media: MEDIA });

beforeEach(() => {
  posted = [];
  ask.mockReset();
  ask.mockResolvedValue(true);
  reply = () => ({ ok: true, media: MEDIA });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init: RequestInit) => {
      const fields: Record<string, string> = {};
      (init.body as FormData).forEach((value, key) => {
        fields[key] = typeof value === "string" ? value : "[file]";
      });
      posted.push({ path, fields });
      return new Response(JSON.stringify(reply(path, fields)), { status: 200, headers: { "Content-Type": "application/json" } });
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function renderField(media: GuideMediaItem[] = MEDIA) {
  const submitted = vi.fn((event: FormEvent) => event.preventDefault());
  const view = render(
    <form onSubmit={submitted}>
      <GuidesField label="آموزش‌ها" value={GUIDES} onChange={vi.fn()} guides={{ media: { g1: media }, media_base: "/settings/guides/media" }} />
    </form>,
  );
  return { ...view, submitted };
}

const stepList = () => screen.getByRole("list", { name: "آموزش تصویری (مرحله‌ای)" });
const videoList = () => screen.getByRole("list", { name: "آموزش ویدیویی" });

describe("guide media editor", () => {
  it("lists the photo steps and the videos apart, with their text, and previews only the server's own files", () => {
    renderField();
    expect(within(stepList()).getAllByRole("listitem").map((row) => row.textContent?.slice(0, 8))).toEqual(["مرحلهٔ ۱", "مرحلهٔ ۲", "مرحلهٔ ۳"]);
    expect(within(stepList()).getByText("برنامه را باز کنید")).toBeTruthy();
    expect(within(stepList()).getByText(HOSTILE)).toBeTruthy();
    expect(within(stepList()).getByText("فایل روی سرور نیست؛ دوباره آپلود کنید.")).toBeTruthy();
    expect(within(videoList()).getByText("ویدیوی ۱")).toBeTruthy();
    expect(within(videoList()).getByText("بدون عنوان")).toBeTruthy();
    expect(screen.getByText("۴ از ۱۰ فایل")).toBeTruthy();
    const sources = Array.from(document.querySelectorAll("img, video")).map((el) => el.getAttribute("src"));
    expect(sources).toEqual([`/settings/guides/media/file/${NAME("a", "jpg")}`, `/settings/guides/media/file/${NAME("b", "mp4")}`]);
    expect(document.querySelector("img[onerror]")).toBeNull();
  });

  it("saves a step's text through its own endpoint without submitting the settings form", async () => {
    const user = userEvent.setup();
    const saved = MEDIA.map((m) => (m.id === "a1b2c3d4e5f6" ? { ...m, caption: "دکمهٔ + را بزنید" } : m));
    reply = () => ({ ok: true, media: saved });
    const { submitted } = renderField();
    await user.click(screen.getByRole("button", { name: "کارهای مرحلهٔ ۱" }));
    await user.click(screen.getByRole("menuitem", { name: "ویرایش توضیح" }));
    const field = await screen.findByRole("textbox", { name: "توضیح مرحله" });
    await user.clear(field);
    await user.type(field, "  دکمهٔ + را بزنید  ");
    await user.click(screen.getByRole("button", { name: "ذخیره" }));
    await waitFor(() => expect(posted).toHaveLength(1));
    expect(posted[0]).toEqual({ path: "/settings/guides/media/caption", fields: { guide_id: "g1", media_id: "a1b2c3d4e5f6", caption: "دکمهٔ + را بزنید", csrf_token: "token" } });
    expect(await within(stepList()).findByText("دکمهٔ + را بزنید")).toBeTruthy();
    expect(submitted).not.toHaveBeenCalled();
  });

  it("will not save a text longer than the limit", async () => {
    const user = userEvent.setup();
    renderField();
    await user.click(screen.getByRole("button", { name: "کارهای ویدیوی ۱" }));
    await user.click(screen.getByRole("menuitem", { name: "ویرایش عنوان" }));
    const field = await screen.findByRole("textbox", { name: "عنوان ویدیو" });
    fireEvent.change(field, { target: { value: "ا".repeat(201) } });
    expect(await screen.findByText("متن بلندتر از حد مجاز است.")).toBeTruthy();
    const save = screen.getByRole("button", { name: "ذخیره" });
    expect(save.hasAttribute("disabled") || save.getAttribute("aria-disabled") === "true").toBe(true);
    expect(posted).toEqual([]);
  });

  it("refuses a wrong or oversized file before uploading, and uploads a good one", async () => {
    const { container } = renderField();
    const [photoInput, videoInput] = Array.from(container.querySelectorAll<HTMLInputElement>("input[type='file']"));
    expect([photoInput.accept, videoInput.accept]).toEqual(["image/jpeg,image/png,image/webp", "video/mp4"]);
    fireEvent.change(photoInput, { target: { files: [new File(["x"], "a.mp4", { type: "video/mp4" })] } });
    expect(screen.getByRole("alert").textContent).toContain("JPG");
    const big = new File(["x"], "b.jpg", { type: "image/jpeg" });
    Object.defineProperty(big, "size", { value: 11 * 1024 * 1024 });
    fireEvent.change(photoInput, { target: { files: [big] } });
    expect(screen.getByRole("alert").textContent).toBe("حجم فایل باید کمتر از ۱۰ مگابایت باشد.");
    expect(posted).toEqual([]);

    fireEvent.change(photoInput, { target: { files: [new File(["x"], "c.png", { type: "image/png" })] } });
    await waitFor(() => expect(posted.map((p) => p.path)).toEqual(["/settings/guides/media/upload"]));
    expect(posted[0].fields).toMatchObject({ guide_id: "g1", file: "[file]" });
    expect(await screen.findByText("مرحله اضافه شد.")).toBeTruthy();
  });

  it("asks before removing a file and moves a step within its own list", async () => {
    const user = userEvent.setup();
    renderField();
    ask.mockResolvedValueOnce(false);
    await user.click(screen.getByRole("button", { name: "کارهای مرحلهٔ ۲" }));
    await user.click(screen.getByRole("menuitem", { name: "حذف" }));
    await waitFor(() => expect(ask).toHaveBeenCalledWith("مرحلهٔ ۲ حذف شود؟", expect.objectContaining({ tone: "danger" })));
    expect(posted).toEqual([]);

    await user.click(screen.getByRole("button", { name: "کارهای مرحلهٔ ۲" }));
    await user.click(screen.getByRole("menuitem", { name: "حذف" }));
    await waitFor(() => expect(posted.map((p) => [p.path, p.fields.media_id])).toEqual([["/settings/guides/media/delete", "c1b2c3d4e5f6"]]));

    await user.click(screen.getByRole("button", { name: "کارهای مرحلهٔ ۱" }));
    expect(screen.queryByRole("menuitem", { name: "انتقال به قبل" })).toBeNull();
    await user.click(screen.getByRole("menuitem", { name: "انتقال به بعد" }));
    await waitFor(() => expect(posted).toHaveLength(2));
    expect(posted[1]).toMatchObject({ path: "/settings/guides/media/move", fields: { media_id: "a1b2c3d4e5f6", direction: "down" } });
  });

  it("shows the server's refusal and offers no upload once the album is full", async () => {
    const full = Array.from({ length: 10 }, (_, i): GuideMediaItem => ({ id: `${i}`.padStart(12, "e"), kind: i < 8 ? "photo" : "video", missing: false, preview: null, from_bot: true }));
    const { container } = renderField(full);
    expect(Array.from(container.querySelectorAll<HTMLInputElement>("input[type='file']")).every((input) => input.disabled)).toBe(true);
    expect(screen.getByText("هر آموزش حداکثر ۱۰ فایل دارد (یک آلبوم تلگرام)؛ برای افزودن، یکی را حذف کنید.")).toBeTruthy();

    reply = () => ({ ok: false, error: "این فایل پیدا نشد." });
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "کارهای مرحلهٔ ۱" }));
    await user.click(screen.getByRole("menuitem", { name: "انتقال به بعد" }));
    expect(await screen.findByText("این فایل پیدا نشد.")).toBeTruthy();
  });
});
