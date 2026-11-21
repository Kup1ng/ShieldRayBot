import { describe, expect, it, vi } from "vitest";

import { prepareReceipt } from "../../screens/account/receipt";
import { assertReadable, receiptKind } from "./receiptFile";

const file = (name: string, type: string) => new File([new Uint8Array(8)], name, { type });

describe("receipt formats", () => {
  it("takes PNG, WEBP, JPG, JPEG and HEIC, by type or, when the browser states none, by name", () => {
    expect(receiptKind(file("a.png", "image/png"))).toBe("png");
    expect(receiptKind(file("a.jpg", "image/jpeg"))).toBe("jpeg");
    expect(receiptKind(file("a.JPEG", ""))).toBe("jpeg");
    expect(receiptKind(file("a.webp", "image/webp"))).toBe("webp");
    expect(receiptKind(file("IMG_1.HEIC", ""))).toBe("heic");
    expect(receiptKind(file("IMG_1.heic", "image/heif"))).toBe("heic");
  });

  it("refuses everything else, including a stated type that contradicts the name", () => {
    expect(receiptKind(file("a.gif", "image/gif"))).toBeNull();
    expect(receiptKind(file("a.svg", "image/svg+xml"))).toBeNull();
    expect(receiptKind(file("a.png", "application/pdf"))).toBeNull();
    expect(receiptKind(file("receipt", ""))).toBeNull();
  });
});

describe("a receipt this device can open", () => {
  it("never decodes PNG or JPEG to check them", async () => {
    const decode = vi.fn();
    vi.stubGlobal("createImageBitmap", decode);
    await assertReadable(file("a.png", "image/png"), "png");
    await assertReadable(file("a.jpg", "image/jpeg"), "jpeg");
    expect(decode).not.toHaveBeenCalled();
  });

  it("opens a WEBP or HEIC once and lets it go", async () => {
    const close = vi.fn();
    vi.stubGlobal("createImageBitmap", vi.fn(async () => ({ width: 4, height: 3, close })));
    await assertReadable(file("IMG_1.HEIC", ""), "heic");
    expect(close).toHaveBeenCalledOnce();
  });

  it("refuses a HEIC the device cannot decode", async () => {
    vi.stubGlobal("createImageBitmap", vi.fn(async () => Promise.reject(new DOMException("unsupported"))));
    await expect(assertReadable(file("IMG_1.HEIC", ""), "heic")).rejects.toThrow();
  });
});

describe("the upload step", () => {
  it("takes a HEIC that came without a stated type, as the drop zone did", async () => {
    // jsdom cannot decode, so the upload step reaches its last check: only JPEG or PNG go as they are.
    await expect(prepareReceipt(file("IMG_1.HEIC", ""))).rejects.toThrow("این نوع تصویر پشتیبانی نمی‌شود");
    await expect(prepareReceipt(file("a.gif", "image/gif"))).rejects.toThrow("تصویر رسید را انتخاب کنید");
  });
});
