import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import "../../test/harness"; // unmounts rendered components after every test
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

const photo = (name = "receipt.png", bytes = 2048) => new File([new Uint8Array(bytes)], name, { type: "image/png" });

function pick(file: File) {
  const input = document.querySelector('input[type="file"]') as HTMLInputElement;
  fireEvent.change(input, { target: { files: [file] } });
}

describe("receipt upload", () => {
  it("shows a chosen photo as uploaded, with its name and size, and lets the customer view it", async () => {
    render(<Host />);
    pick(photo("receipt.png", 2048));
    expect(await screen.findByText("بارگذاری شد")).toBeTruthy();
    expect(screen.getByText("receipt.png")).toBeTruthy();
    expect(screen.getByText("۲ کیلوبایت")).toBeTruthy();
    await userEvent.setup().click(screen.getByRole("button", { name: "مشاهدهٔ رسید" }));
    expect(await screen.findByRole("img", { name: "پیش‌نمایش رسید" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "بستن رسید" })).toBeTruthy();
  });

  it("cancelling hands no file to the payment, keeps the receipt listed as cancelled, and can bring it back", async () => {
    const files: Array<File | null> = [];
    render(<Host onChange={(f) => files.push(f)} />);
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

  it("refuses a file that is not a photo and passes nothing on", () => {
    const files: Array<File | null> = [];
    render(<Host onChange={(f) => files.push(f)} />);
    pick(new File(["%PDF"], "receipt.pdf", { type: "application/pdf" }));
    expect(screen.getByRole("alert").textContent).toContain("این فایل عکس نیست");
    expect(files).toHaveLength(0);
    expect(screen.queryByText("بارگذاری شد")).toBeNull();
  });

  it("shows a hostile file name as text, never as markup", async () => {
    render(<Host />);
    pick(photo(HOSTILE_NAME));
    await waitFor(() => expect(screen.getByText(HOSTILE_NAME)).toBeTruthy());
    expect(document.querySelector("img[onerror]")).toBeNull();
  });
});
