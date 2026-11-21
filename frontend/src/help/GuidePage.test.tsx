import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";

import { groupTopics, topicHref } from "./catalog";
import { loadPageBody, loadTopics } from "./content";
import { GuideBody } from "./GuideBody";
import { GuidePage } from "./GuidePage";
import { splitBlocks } from "./markdown";

afterEach(cleanup);

const SAMPLE = [
  "## نصب سریع",
  "",
  "متن با **تأکید**، `کد` و [مالی](../finance/index.html) و [سایت](https://example.com/docs).",
  "",
  "| نقش | چه می‌بیند |",
  "|-----|------------|",
  "| `admin` | همه چیز |",
  "",
  "```bash",
  "bash get.sh",
  "```",
  "",
  ":::warn",
  "پورت **۹۰۰۰** را باز کنید.",
  ":::",
  "",
  "## بعدی",
  "",
  "[خطرناک](javascript:alert(1)) و <script>alert(1)</script> و <img src=x onerror=alert(2)>",
].join("\n");

describe("GuideBody", () => {
  it("renders headings with anchors, a scrollable table, a code block and a callout", async () => {
    const { container } = render(<GuideBody blocks={splitBlocks(SAMPLE)} />);
    expect(screen.getByRole("heading", { name: "نصب سریع" }).closest("[id]")?.id).toBe("نصب-سریع");
    expect(screen.getByRole("heading", { name: "بعدی" })).toBeTruthy();
    const region = screen.getByRole("region", { name: "جدول" });
    expect(within(region).getByRole("table")).toBeTruthy();
    expect(within(region).getByText("همه چیز")).toBeTruthy();
    await waitFor(() => expect(container.querySelector("[data-slot='code-block']")?.textContent).toContain("bash get.sh"));
    expect(screen.getByText("هشدار")).toBeTruthy();
    expect(screen.getByText("۹۰۰۰").tagName).toBe("STRONG");
  });

  it("sends guide links to /help/ and opens other sites safely in a new tab", () => {
    render(<GuideBody blocks={splitBlocks(SAMPLE)} />);
    expect(screen.getByRole("link", { name: "مالی" }).getAttribute("href")).toBe("/help/finance/");
    const external = screen.getByRole("link", { name: "سایت" });
    expect(external.getAttribute("target")).toBe("_blank");
    expect(external.getAttribute("rel")).toBe("noopener noreferrer");
  });

  it("never turns a javascript: link or raw HTML in the source into live markup", () => {
    const { container } = render(<GuideBody blocks={splitBlocks(SAMPLE)} />);
    expect(screen.queryByRole("link", { name: "خطرناک" })).toBeNull();
    expect(screen.getByText(/خطرناک/)).toBeTruthy();
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(container.innerHTML).not.toContain("javascript:");
  });
});

describe("GuidePage", () => {
  const topics = loadTopics();

  it("lists the topics in the catalog's order in the sidebar", () => {
    const { container } = render(<GuidePage topics={topics} topic={null} blocks={splitBlocks(loadPageBody("index"))} />);
    const sidebar = container.querySelector(".panel-sidebar");
    expect(sidebar).not.toBeNull();
    const hrefs = [...sidebar!.querySelectorAll("[data-slot='sidebar-menu-item']")].map((item) => item.getAttribute("data-href"));
    expect(hrefs).toEqual(groupTopics(topics).flatMap((group) => group.topics).map(topicHref));
  });

  it("marks the open topic, links its neighbours and offers the panel page it explains", () => {
    const topic = topics.find((item) => item.id === "finance")!;
    const index = topics.indexOf(topic);
    render(<GuidePage topics={topics} topic={topic} blocks={splitBlocks(loadPageBody("finance"))} />);
    expect(screen.getAllByRole("heading", { name: topic.title }).length).toBeGreaterThan(0);
    const pager = screen.getByRole("navigation", { name: "صفحهٔ قبل و بعد" });
    expect(within(pager).getByRole("link", { name: new RegExp(topics[index - 1].title) }).getAttribute("href")).toBe(topicHref(topics[index - 1]));
    expect(within(pager).getByRole("link", { name: new RegExp(topics[index + 1].title) }).getAttribute("href")).toBe(topicHref(topics[index + 1]));
    expect(screen.getByRole("link", { name: /باز کردن در پنل/ }).getAttribute("href")).toBe(topic.panel);
    expect(document.querySelector("[data-current='true']")?.textContent).toContain(topic.title);
  });

  it("filters the sidebar as the reader types and says so when nothing matches", async () => {
    const { container } = render(<GuidePage topics={topics} topic={null} blocks={splitBlocks(loadPageBody("index"))} />);
    const shown = () => [...container.querySelectorAll(".panel-sidebar [data-slot='sidebar-menu-item']")].map((item) => item.getAttribute("data-href"));
    const box = container.querySelector(".panel-sidebar input[type='search']") as HTMLInputElement;
    await userEvent.type(box, "پلن");
    expect(shown()[0]).toBe("/help/plans/");
    expect(shown().length).toBeLessThan(topics.length);
    await userEvent.clear(box);
    expect(shown()).toHaveLength(topics.length);
    await userEvent.type(box, "zzzzzz");
    expect(shown()).toEqual([]);
    expect(within(container.querySelector(".panel-sidebar") as HTMLElement).getByText(/نتیجه‌ای پیدا نشد/)).toBeTruthy();
  });
});
