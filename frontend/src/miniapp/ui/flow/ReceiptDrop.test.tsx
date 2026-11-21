import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { MiniShell } from "../../layout/MiniShell";
import { fakeApi, renderMini } from "../../test/harness";
import { ReceiptDrop } from "./ReceiptDrop";

const HOSTILE_NAME = '<img src=x onerror="alert(1)">.png';

function Host({ onChange }: { onChange?: (file: File | null) => void }) {
  const [file, setFile] = useState<File | null>(null);
  return (
    <ReceiptDrop
      file={file}
      onFile={(next) => {
        setFile(next);
        onChange?.(next);
      }}
    />
  );
}

function show(onChange?: (file: File | null) => void) {
  fakeApi({});
  renderMini(
    <MiniShell>
      <Host onChange={onChange} />
    </MiniShell>,
  );
}

const photo = (name = "receipt.png", bytes = 2048, type = "image/png") => new File([new Uint8Array(bytes)], name, { type });

const input = () => document.querySelector('input[type="file"]') as HTMLInputElement;

function pick(...files: File[]) {
  fireEvent.change(input(), { target: { files } });
}

describe("receipt upload", () => {
  it("shows a chosen photo as uploaded, with its name and size, and opens it in a bottom sheet", async () => {
    show();
    pick(photo("receipt.png", 2048));
    expect(await screen.findByText("بارگذاری شد")).toBeTruthy();
    expect(screen.getByText("receipt.png")).toBeTruthy();
    expect(screen.getByText("۲ کیلوبایت")).toBeTruthy();
    await userEvent.setup().click(screen.getByRole("button", { name: "مشاهدهٔ رسید" }));
    const sheet = await screen.findByRole("dialog");
    expect(within(sheet).getByText("رسید پرداخت")).toBeTruthy();
    expect(await within(sheet).findByRole("img", { name: "پیش‌نمایش رسید" })).toBeTruthy();
  });

  it("cancelling hands no file to the payment, keeps the receipt listed as cancelled, and can bring it back", async () => {
    const files: Array<File | null> = [];
    show((f) => files.push(f));
    const chosen = photo();
    pick(chosen);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "لغو رسید" }));
    expect(files.at(-1)).toBeNull();
    expect(screen.getByText("لغو شد")).toBeTruthy();
    // The drop zone is back for another photo.
    expect(screen.getByText(/عکس را اینجا رها کنید/)).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "بازگرداندن" }));
    expect(files.at(-1)).toBe(chosen);
    expect(screen.getByText("بارگذاری شد")).toBeTruthy();
    expect(screen.queryByText("لغو شد")).toBeNull();
  });

  it("offers only the five formats in the picker and takes one file at a time", () => {
    show();
    expect(input().accept.split(",")).toEqual(expect.arrayContaining([".png", ".webp", ".jpg", ".jpeg", ".heic", "image/heic"]));
    expect(input().multiple).toBe(false);
    expect(screen.getByText("PNG, WEBP, JPG, JPEG, HEIC")).toBeTruthy();
  });

  it("refuses another format, and a PDF, and passes nothing on", async () => {
    const files: Array<File | null> = [];
    show((f) => files.push(f));
    pick(new File(["%PDF"], "receipt.pdf", { type: "application/pdf" }));
    expect((await screen.findByRole("alert")).textContent).toContain("فقط عکس PNG، WEBP، JPG، JPEG، HEIC پذیرفته می‌شود");
    pick(photo("receipt.gif", 64, "image/gif"));
    expect(screen.getByRole("alert").textContent).toContain("پذیرفته می‌شود");
    expect(files).toHaveLength(0);
    expect(screen.queryByText("بارگذاری شد")).toBeNull();
  });

  it("refuses more than one receipt at once", async () => {
    const files: Array<File | null> = [];
    show((f) => files.push(f));
    const zone = screen.getByText(/عکس را اینجا رها کنید/).closest("label") as HTMLLabelElement;
    fireEvent.drop(zone, { dataTransfer: { files: [photo("a.png"), photo("b.png")] } });
    expect((await screen.findByRole("alert")).textContent).toContain("فقط یک رسید");
    expect(files).toHaveLength(0);
  });

  it("says so when the device cannot open a HEIC photo, and passes nothing on", async () => {
    const files: Array<File | null> = [];
    show((f) => files.push(f));
    // jsdom has no image decoder, like a phone that cannot read HEIC.
    pick(photo("IMG_0001.HEIC", 64, ""));
    expect((await screen.findByRole("alert")).textContent).toContain("این عکس در این دستگاه باز نشد");
    expect(files).toHaveLength(0);
  });

  it("shows a hostile file name as text, never as markup", async () => {
    show();
    pick(photo(HOSTILE_NAME));
    await waitFor(() => expect(screen.getByText(HOSTILE_NAME)).toBeTruthy());
    expect(document.querySelector("img[onerror]")).toBeNull();
  });
});
