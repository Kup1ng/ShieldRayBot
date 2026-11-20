import { describe, expect, it } from "vitest";

import { buildEditFields, nextStep, type EditFormState } from "./editFields";
import { addId, formatIdList, parseIdList } from "./idList";

const BASE: EditFormState = {
  perms: ["orders", "payments"],
  webPassword: "",
  botAdminIds: ["111", "222"],
  isActive: true,
};

describe("edit form fields", () => {
  it("posts the names the old form used and leaves the password out when empty", () => {
    const fields = buildEditFields(BASE);
    expect(fields).toEqual({
      perm_orders: true,
      perm_payments: true,
      bot_admin_ids: "111,222",
      is_active: true,
    });
  });

  it("sends a new password only when typed", () => {
    expect(buildEditFields({ ...BASE, webPassword: " new-pass " })).toMatchObject({ web_password: "new-pass" });
  });

  it("never posts the removed PasarGuard admin fields", () => {
    const fields = buildEditFields({ ...BASE, webPassword: "x" });
    for (const key of ["pg_admin_username", "pg_role_id", "share_pg_panel_url", "pg_api_key", "clear_pg_api_key", "allow_volume_oversell", "volume_oversell_shown"]) {
      expect(fields).not.toHaveProperty(key);
    }
  });
});

describe("what happens after an action", () => {
  it("stays on the page while the handler points back to this shop", () => {
    expect(nextStep("/resellers?edit=7", 7)).toBe("stay");
    expect(nextStep(undefined, 7)).toBe("stay");
  });

  it("leaves when the handler goes to the list or another shop", () => {
    expect(nextStep("/resellers", 7)).toBe("leave");
    expect(nextStep("/resellers?edit=8", 7)).toBe("leave");
  });

  it("never follows an address outside the panel", () => {
    expect(nextStep("//evil.example", 7)).toBe("stay");
    expect(nextStep("https://evil.example/resellers", 7)).toBe("stay");
  });
});

describe("telegram id list", () => {
  it("keeps unique digit ids and drops the rest", () => {
    expect(parseIdList("111, 222 ،111;abc,۳۳۳")).toEqual(["111", "222", "333"]);
    expect(formatIdList(["1", "2"])).toBe("1,2");
  });

  it("adds one valid id and ignores a repeated or invalid one", () => {
    expect(addId(["1"], "2")).toEqual(["1", "2"]);
    expect(addId(["1"], "1")).toEqual(["1"]);
    expect(addId(["1"], "x")).toEqual(["1"]);
  });
});
