import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { BrandMark } from "./BrandMark";

const LIGHT = "/media/uploads/brand_r5_aaaaaaaaaaaa.png";
const DARK = "/media/uploads/brand_r5_bbbbbbbbbbbb.png";
const HOSTILE = [
  "https://evil.example/x.png",
  "//evil.example/x.png",
  "javascript:alert(1)",
  "/media/uploads/../x.png",
  '/media/uploads/x.png" onerror="alert(1)',
  "data:image/png;base64,AAAA",
];

const images = () => Array.from(document.querySelectorAll("img"));
const defaultSrc = () => {
  render(<BrandMark />);
  const src = images()[0].getAttribute("src");
  cleanup();
  return src;
};

describe("BrandMark", () => {
  afterEach(cleanup);

  it("draws one image from the light logo alone, with the name as its text", () => {
    render(<BrandMark logoUrl={LIGHT} name="Nova" />);
    expect(images()).toHaveLength(1);
    expect(images()[0].getAttribute("src")).toBe(LIGHT);
    expect(screen.getByRole("img", { name: "Nova" })).toBe(images()[0]);
  });

  it("draws one image when the dark logo is the same file", () => {
    render(<BrandMark logoUrl={LIGHT} darkLogoUrl={LIGHT} name="Nova" />);
    expect(images()).toHaveLength(1);
  });

  it("draws both logos and lets the theme class pick one in CSS, with no script", () => {
    render(<BrandMark logoUrl={LIGHT} darkLogoUrl={DARK} name="Nova" size={30} />);
    const [light, dark] = images();
    expect(light.getAttribute("src")).toBe(LIGHT);
    expect(dark.getAttribute("src")).toBe(DARK);
    expect(light.classList.contains("dark:hidden")).toBe(true);
    expect(light.classList.contains("hidden")).toBe(false);
    expect(dark.classList.contains("hidden")).toBe(true);
    expect(dark.classList.contains("dark:block")).toBe(true);
    expect(light.getAttribute("width")).toBe("30");
    expect(dark.getAttribute("width")).toBe("30");
  });

  it("names the pair once for screen readers", () => {
    render(<BrandMark logoUrl={LIGHT} darkLogoUrl={DARK} name="Nova" />);
    expect(screen.getAllByRole("img", { name: "Nova" })).toHaveLength(1);
    for (const image of images()) expect(image.getAttribute("alt")).toBe("");
  });

  it("shows the name as text, not as an image label, when asked to", () => {
    render(<BrandMark logoUrl={LIGHT} darkLogoUrl={DARK} name="Nova" showName />);
    expect(screen.getByText("Nova")).toBeTruthy();
    expect(screen.queryByRole("img", { name: "Nova" })).toBeNull();
  });

  it("uses the light logo in dark mode too when there is no dark logo", () => {
    render(<BrandMark logoUrl={LIGHT} />);
    expect(images()).toHaveLength(1);
    expect(images()[0].className).not.toContain("hidden");
  });

  it("keeps the ShieldRay mark in both themes with no logo at all", () => {
    render(<BrandMark />);
    expect(images()).toHaveLength(1);
    expect(images()[0].getAttribute("src")).toContain("shieldray-logo.png");
  });

  it("shows a dark logo next to the default mark when only the dark one is given", () => {
    const fallback = defaultSrc();
    render(<BrandMark darkLogoUrl={DARK} />);
    const [light, dark] = images();
    expect(light.getAttribute("src")).toBe(fallback);
    expect(dark.getAttribute("src")).toBe(DARK);
  });

  it("drops every URL that is not a same-origin path, for both logos", () => {
    const fallback = defaultSrc();
    for (const url of HOSTILE) {
      render(<BrandMark logoUrl={url} darkLogoUrl={url} />);
      expect(images().map((image) => image.getAttribute("src")), url).toEqual([fallback]);
      cleanup();
      render(<BrandMark logoUrl={LIGHT} darkLogoUrl={url} />);
      expect(images().map((image) => image.getAttribute("src")), url).toEqual([LIGHT]);
      expect(document.querySelector("img[onerror]")).toBeNull();
      cleanup();
    }
  });

  it("keeps a hostile name as plain text", () => {
    const name = "<img src=x onerror=alert(1)>";
    render(<BrandMark logoUrl={LIGHT} darkLogoUrl={DARK} name={name} />);
    expect(document.querySelector("img[onerror]")).toBeNull();
    expect(screen.getByRole("img", { name })).toBeTruthy();
  });
});
