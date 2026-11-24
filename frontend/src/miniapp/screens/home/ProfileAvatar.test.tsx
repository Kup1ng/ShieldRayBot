import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fakeApi } from "../../test/harness";
import { ProfileAvatar, avatarInitial, avatarTone, resetProfilePhoto } from "./ProfileAvatar";

const PHOTO = "GET /api/mini/me/photo";

describe("home avatar", () => {
  beforeEach(() => {
    resetProfilePhoto();
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: vi.fn(() => "blob:photo") }));
  });
  afterEach(() => resetProfilePhoto());

  it("takes the first letter of the Telegram name, a whole character, capitalised", () => {
    expect(avatarInitial("علی مرادی")).toBe("ع");
    expect(avatarInitial("  mahan")).toBe("M");
    expect(avatarInitial("😀 x")).toBe("😀");
    expect(avatarInitial("")).toBe("");
  });

  it("gives a person the same colour every time, from seven", () => {
    expect(avatarTone(1010)).toBe(avatarTone(1010));
    expect(new Set(Array.from({ length: 14 }, (_, i) => avatarTone(i))).size).toBe(7);
    expect(avatarTone(-3)).toBe(avatarTone(3));
  });

  it("shows the Telegram photo over the initial once the server sends it", async () => {
    fakeApi({ [PHOTO]: () => ({ json: "jpeg-bytes", headers: { "Content-Type": "image/jpeg" } }) });
    const { container } = render(<ProfileAvatar userId={1010} name="علی" />);
    expect(container.textContent).toBe("ع");
    await waitFor(() => expect(container.querySelector("img")?.getAttribute("src")).toBe("blob:photo"));
  });

  it("keeps the initial on its colour when there is no photo or the server cannot read it", async () => {
    const api = fakeApi({ [PHOTO]: () => ({ status: 204 }) });
    const { container } = render(<ProfileAvatar userId={1010} name="علی" />);
    await waitFor(() => expect(api.callsTo("GET", "/api/mini/me/photo")).toHaveLength(1));
    expect(container.querySelector("img")).toBeNull();
    expect((container.firstElementChild as HTMLElement).style.backgroundColor).toBe(`var(--tile-${avatarTone(1010)})`);
    expect(screen.getByText("ع")).toBeTruthy();
  });

  it("asks for the photo once per visit", async () => {
    const api = fakeApi({ [PHOTO]: () => ({ status: 204 }) });
    const first = render(<ProfileAvatar userId={1} name="a" />);
    await waitFor(() => expect(api.callsTo("GET", "/api/mini/me/photo")).toHaveLength(1));
    first.unmount();
    render(<ProfileAvatar userId={1} name="a" />);
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(api.callsTo("GET", "/api/mini/me/photo")).toHaveLength(1);
  });
});
