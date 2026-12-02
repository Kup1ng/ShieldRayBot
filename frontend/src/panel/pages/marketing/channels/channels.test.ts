import { describe, expect, it } from "vitest";

import { newButtonRow } from "../../messageButtons/buttonRows";
import {
  buildAttachForm, buildAutoForm, buildPublishForm, buildRowsForm, channelPage, isPostable, parseChannelRoute, pathOnly, postPage, safeWebUrl,
} from "./channels";

const GROUPS = [{ label: "خرید", targets: [{ value: "shop", label: "خرید سرویس" }] }];

function entries(form: FormData): [string, string][] {
  return [...form.entries()].map(([key, value]) => [key, typeof value === "string" ? value : value.name]);
}

describe("channel routes", () => {
  it("reads the list, a channel and a post for the owner and for a shop", () => {
    expect(parseChannelRoute("/channels")).toEqual({ base: "/channels", channelId: null, postId: null });
    expect(parseChannelRoute("/shop-channels/12")).toEqual({ base: "/shop-channels", channelId: 12, postId: null });
    expect(parseChannelRoute("/channels/posts/5/")).toEqual({ base: "/channels", channelId: null, postId: 5 });
  });

  it("refuses anything else, so an address is never turned into an API path", () => {
    for (const path of ["/channels/../users", "/channels/abc", "/channels/1/2", "/other/channels/1", "", "/channelsx", "//channels"]) {
      expect(parseChannelRoute(path)).toBeNull();
    }
  });

  it("builds page addresses from the server's page path", () => {
    expect(channelPage("/shop-channels", 4)).toBe("/shop-channels/4");
    expect(postPage("/channels", 9)).toBe("/channels/posts/9");
  });
});

describe("links from the server", () => {
  it("keeps only http and https links", () => {
    expect(safeWebUrl("https://t.me/c/1")).toBe("https://t.me/c/1");
    expect(safeWebUrl("javascript:alert(1)")).toBeNull();
    expect(safeWebUrl("data:text/html,x")).toBeNull();
    expect(safeWebUrl("//evil.example")).toBeNull();
    expect(safeWebUrl("")).toBeNull();
    expect(safeWebUrl(null)).toBeNull();
  });

  it("drops the flash query from the address a handler redirected to", () => {
    expect(pathOnly("/channels/posts/5?ok=%D8%A7")).toBe("/channels/posts/5");
    expect(pathOnly(undefined)).toBeUndefined();
  });
});

describe("channel forms", () => {
  const row = { ...newButtonRow(GROUPS), label: " خرید " };

  it("posts a publish with the channel, the token, every button field and a schedule only when asked", () => {
    const now = buildPublishForm({ channelId: "4", text: "سلام", token: "t".repeat(32), rows: [row] });
    expect(entries(now)).toEqual([
      ["channel_id", "4"], ["text", "سلام"], ["request_token", "t".repeat(32)],
      ["btn_target", "shop"], ["btn_label", "خرید"], ["btn_url", ""], ["btn_style", ""], ["btn_plan", ""],
    ]);
    const later = buildPublishForm({ channelId: "4", text: "x", token: "t", rows: [], schedule: { day: "1", time: "9:05" } });
    expect(entries(later).slice(3)).toEqual([["schedule", "1"], ["send_day", "1"], ["send_time", "09:05"]]);
  });

  it("sends the media file under the field the server reads", () => {
    const file = new File(["x"], "a.png", { type: "image/png" });
    expect(entries(buildPublishForm({ channelId: "4", text: "", token: "t", rows: [], media: file }))).toContainEqual(["media", "a.png"]);
  });

  it("trims the post link of an attach and keeps the rows", () => {
    const form = buildAttachForm("  https://t.me/sale_channel/77 ", [row]);
    expect(form.get("post_link")).toBe("https://t.me/sale_channel/77");
    expect(form.getAll("btn_target")).toEqual(["shop"]);
  });

  it("posts the automatic rows even when the switch is off, and the switch only when it is on", () => {
    expect(buildAutoForm(false, [row]).has("auto_enabled")).toBe(false);
    expect(buildAutoForm(false, [row]).getAll("btn_label")).toEqual(["خرید"]);
    expect(buildAutoForm(true, [row]).get("auto_enabled")).toBe("1");
    expect([...buildRowsForm([]).keys()]).toEqual([]);
  });

  it("offers only an active channel the bot may post in", () => {
    expect(isPostable({ status: "active", can_post: true })).toBe(true);
    expect(isPostable({ status: "active", can_post: false })).toBe(false);
    expect(isPostable({ status: "pending", can_post: true })).toBe(false);
  });
});
