import { describe, expect, it, vi } from "vitest";

import { waitForService, withoutRestartFlag } from "./restartWatch";

function clock() {
  let time = 0;
  return { now: () => time, sleep: async (ms: number) => void (time += ms) };
}

describe("waitForService", () => {
  it("is back as soon as the service answers after it was seen down", async () => {
    const { now, sleep } = clock();
    const answers = [true, false, false, true];
    const probe = vi.fn(async () => answers.shift() ?? true);
    // The first answer comes from the old process (not settled yet and never down): it does not count.
    await expect(waitForService({ signal: new AbortController().signal, probe, sleep, now })).resolves.toBe("back");
    expect(probe).toHaveBeenCalledTimes(4);
  });

  it("counts an answer once the settle time has passed even when the outage was missed", async () => {
    const { now, sleep } = clock();
    const probe = vi.fn(async () => true);
    await expect(waitForService({ signal: new AbortController().signal, probe, sleep, now })).resolves.toBe("back");
    expect(probe.mock.calls.length).toBeGreaterThan(4);
  });

  it("gives up as slow when the service never comes back", async () => {
    const { now, sleep } = clock();
    const probe = vi.fn(async () => false);
    await expect(waitForService({ signal: new AbortController().signal, probe, sleep, now })).resolves.toBe("slow");
    expect(probe).toHaveBeenCalledTimes(45);
  });

  it("stops when the page goes away", async () => {
    const controller = new AbortController();
    const probe = vi.fn(async () => false);
    const sleep = async () => controller.abort();
    await expect(waitForService({ signal: controller.signal, probe, sleep })).resolves.toBe("stopped");
    expect(probe).not.toHaveBeenCalled();
  });
});

describe("withoutRestartFlag", () => {
  it("drops only the restart flag", () => {
    expect(withoutRestartFlag("?restarting=1")).toBe("");
    expect(withoutRestartFlag("?next=%2Fhome&restarting=1")).toBe("?next=%2Fhome");
    expect(withoutRestartFlag("")).toBe("");
  });
});
