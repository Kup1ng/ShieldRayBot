import { describe, expect, it } from "vitest";

import type { HelpTopic } from "./catalog";
import { normalizeQuery, searchTopics } from "./search";

function topic(id: string, patch: Partial<HelpTopic> = {}): HelpTopic {
  return { id, title: id, summary: "", slug: id, panel: "/", roles: ["owner"], nav_group: "شروع", icon: "rocket", aliases: [], ...patch };
}

const TOPICS = [
  topic("finance", { title: "مالی", summary: "سفارش‌ها، رسید کارت‌به‌کارت و تأیید پرداخت", aliases: ["پرداخت", "رسید"] }),
  topic("plans", { title: "پلن‌ها", summary: "ساخت و ویرایش پلن فروش", aliases: ["تعرفه"] }),
  topic("inbox", { title: "مرکز اقدام", summary: "رسیدهای منتظر و تیکت‌ها" }),
];

describe("searchTopics", () => {
  it("returns nothing for an empty query so the caller shows the whole list", () => {
    expect(searchTopics("   ", TOPICS)).toEqual([]);
  });

  it("ranks a title match above an alias and a summary match", () => {
    expect(searchTopics("پلن", TOPICS).map((item) => item.id)).toEqual(["plans"]);
    expect(searchTopics("رسید", TOPICS).map((item) => item.id)).toEqual(["finance", "inbox"]);
  });

  it("folds Arabic letter forms into the Persian ones", () => {
    expect(normalizeQuery("كارت ي")).toBe("کارت ی");
    expect(searchTopics("كارت", TOPICS).map((item) => item.id)).toEqual(["finance"]);
  });

  it("finds a topic by one word of a longer query and by an alias", () => {
    expect(searchTopics("ساخت پلن جدید", TOPICS)[0].id).toBe("plans");
    expect(searchTopics("تعرفه", TOPICS).map((item) => item.id)).toEqual(["plans"]);
  });

  it("returns nothing when no topic matches", () => {
    expect(searchTopics("zzzz", TOPICS)).toEqual([]);
  });
});
