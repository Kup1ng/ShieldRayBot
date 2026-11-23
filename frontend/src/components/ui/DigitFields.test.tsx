import { Input, Label } from "@heroui/react";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { LatinTextField, NumericTextField } from "./DigitFields";

afterEach(cleanup);

function Amount({ onValue, initial = "" }: { onValue: (value: string) => void; initial?: string }) {
  const [value, setValue] = useState(initial);
  return (
    <NumericTextField
      value={value}
      onChange={(next) => {
        setValue(next);
        onValue(next);
      }}
    >
      <Label>مبلغ</Label>
      <Input />
    </NumericTextField>
  );
}

function Code({ onValue }: { onValue: (value: string) => void }) {
  const [value, setValue] = useState("");
  return (
    <LatinTextField
      value={value}
      onChange={(next) => {
        setValue(next);
        onValue(next);
      }}
    >
      <Label>کد</Label>
      <Input />
    </LatinTextField>
  );
}

describe("NumericTextField", () => {
  it("shows Persian digits and keeps English digits, whichever script was typed", async () => {
    const seen = vi.fn();
    render(<Amount onValue={seen} />);
    const input = screen.getByLabelText("مبلغ") as HTMLInputElement;

    await userEvent.type(input, "۱۲۳");
    expect(input.value).toBe("۱۲۳");
    expect(seen).toHaveBeenLastCalledWith("123");

    await userEvent.clear(input);
    await userEvent.type(input, "123");
    expect(input.value).toBe("۱۲۳");
    expect(seen).toHaveBeenLastCalledWith("123");
  });

  it("drops what is not part of a whole number", async () => {
    const seen = vi.fn();
    render(<Amount onValue={seen} />);
    const input = screen.getByLabelText("مبلغ") as HTMLInputElement;
    await userEvent.type(input, "1a,5٬0.");
    expect(input.value).toBe("۱۵۰");
    expect(seen).toHaveBeenLastCalledWith("150");
  });

  it("shows a value that came from the server in Persian digits", () => {
    render(<Amount onValue={vi.fn()} initial="50000" />);
    expect((screen.getByLabelText("مبلغ") as HTMLInputElement).value).toBe("۵۰۰۰۰");
  });

  it("keeps the caret where the person typed in the middle of the number", async () => {
    render(<Amount onValue={vi.fn()} initial="14" />);
    const input = screen.getByLabelText("مبلغ") as HTMLInputElement;
    input.focus();
    input.setSelectionRange(1, 1);
    await userEvent.keyboard("2");
    expect(input.value).toBe("۱۲۴");
    expect(input.selectionStart).toBe(2);
  });
});

describe("LatinTextField", () => {
  it("turns typed Persian digits into English ones in the shown value and the state", async () => {
    const seen = vi.fn();
    render(<Code onValue={seen} />);
    const input = screen.getByLabelText("کد") as HTMLInputElement;
    await userEvent.type(input, "OFF۲۰");
    expect(input.value).toBe("OFF20");
    expect(seen).toHaveBeenLastCalledWith("OFF20");
  });
});
