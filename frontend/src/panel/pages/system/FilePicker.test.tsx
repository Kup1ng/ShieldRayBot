import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { FilePicker } from "./FilePicker";

afterEach(cleanup);

function Host({ onFile }: { onFile?: (file: File | null) => void }) {
  const [file, setFile] = useState<File | null>(null);
  return (
    <FilePicker
      label="لوگو"
      accept=".png"
      file={file}
      onFile={(next) => {
        setFile(next);
        onFile?.(next);
      }}
      help="PNG"
    />
  );
}

const input = () => document.querySelector('input[type="file"]') as HTMLInputElement;

describe("panel file picker", () => {
  it("speaks Persian: the browser's own control is hidden and the row says what is chosen", () => {
    render(<Host />);
    expect(input().className).toContain("sr-only");
    expect(screen.getByText("فایلی انتخاب نشده")).toBeTruthy();
    expect(screen.getByRole("button", { name: "انتخاب فایل" })).toBeTruthy();
    // The field keeps its label for screen readers and forms.
    expect(screen.getByLabelText("لوگو")).toBe(input());
  });

  it("opens the browser's chooser from «انتخاب فایل»", async () => {
    render(<Host />);
    const click = vi.spyOn(input(), "click");
    await userEvent.setup().click(screen.getByRole("button", { name: "انتخاب فایل" }));
    expect(click).toHaveBeenCalledOnce();
  });

  it("shows the picked file's name and size, then lets it be taken back", async () => {
    const files: Array<File | null> = [];
    render(<Host onFile={(f) => files.push(f)} />);
    fireEvent.change(input(), { target: { files: [new File([new Uint8Array(3072)], "logo.png", { type: "image/png" })] } });
    expect(screen.getByText("logo.png")).toBeTruthy();
    expect(screen.getByText("۳")).toBeTruthy();
    expect(screen.getByRole("button", { name: "تغییر فایل" })).toBeTruthy();
    await userEvent.setup().click(screen.getByRole("button", { name: "برداشتن فایل" }));
    expect(files.at(-1)).toBeNull();
    expect(screen.getByText("فایلی انتخاب نشده")).toBeTruthy();
  });
});
