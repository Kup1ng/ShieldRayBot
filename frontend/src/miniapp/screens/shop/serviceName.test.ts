import { describe, expect, it } from "vitest";

import {
  NAME_BAD_CHARS,
  NAME_HAS_SPACE,
  NAME_REQUIRED,
  NAME_TOO_LONG,
  NAME_TOO_SHORT,
  cleanServiceName,
  randomServiceName,
  serviceNameProblem,
} from "./serviceName";

describe("service name rules", () => {
  it("accepts 3 to 16 English letters or digits and cleans the name the way the server does", () => {
    expect(serviceNameProblem("abc")).toBeNull();
    expect(serviceNameProblem("1abc")).toBeNull();
    expect(serviceNameProblem(" @MyName1 ")).toBeNull();
    expect(cleanServiceName(" @MyName1 ")).toBe("myname1");
    expect(serviceNameProblem("a".repeat(16))).toBeNull();
  });

  it("reads Persian digits typed in a name as the same English digits", () => {
    expect(cleanServiceName("Ali۱۲")).toBe("ali12");
    expect(serviceNameProblem("ali۱۲")).toBeNull();
    expect(serviceNameProblem("علی۱۲")).toBe(NAME_BAD_CHARS);
  });

  it("asks for a name when it is empty", () => {
    expect(serviceNameProblem("")).toBe(NAME_REQUIRED);
    expect(serviceNameProblem("   ")).toBe(NAME_REQUIRED);
    expect(serviceNameProblem("@")).toBe(NAME_REQUIRED);
  });

  it("says which rule a name breaks", () => {
    expect(serviceNameProblem("a b")).toBe(NAME_HAS_SPACE);
    expect(serviceNameProblem("ab\tc")).toBe(NAME_HAS_SPACE);
    for (const bad of ["my_name", "ab-c", "نام", "<b>x</b>", "a.b"]) expect(serviceNameProblem(bad)).toBe(NAME_BAD_CHARS);
    expect(serviceNameProblem("a".repeat(17))).toBe(NAME_TOO_LONG);
    expect(serviceNameProblem("ab")).toBe(NAME_TOO_SHORT);
  });

  it("makes random names that are always valid", () => {
    for (let i = 0; i < 200; i += 1) expect(serviceNameProblem(randomServiceName())).toBeNull();
    expect(randomServiceName(() => 0)).toBe("aaaaaaaa");
    expect(randomServiceName(() => 0.999999)).toBe("z9999999");
  });
});
