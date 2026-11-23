import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { MoneyInput, TextInput } from "./Fields";

afterEach(cleanup);

type Spec = Partial<React.ComponentProps<typeof TextInput>>;

function Field({ onValue, initial = "", ...spec }: Spec & { onValue: (value: string) => void; initial?: string }) {
  const [value, setValue] = useState(initial);
  return (
    <TextInput
      label="مقدار"
      {...spec}
      value={value}
      onChange={(next) => {
        setValue(next);
        onValue(next);
      }}
    />
  );
}

const box = () => screen.getByRole("textbox", { name: /مقدار/ }) as HTMLInputElement;

describe("TextInput as a number field", () => {
  it("shows «۱۲۳» and keeps 123 whether the person types Persian or English digits", async () => {
    const seen = vi.fn();
    render(<Field type="number" onValue={seen} />);
    await userEvent.type(box(), "۱۲۳");
    expect(box().value).toBe("۱۲۳");
    expect(seen).toHaveBeenLastCalledWith("123");
    await userEvent.clear(box());
    await userEvent.type(box(), "123");
    expect(box().value).toBe("۱۲۳");
    expect(seen).toHaveBeenLastCalledWith("123");
  });

  it("takes a decimal point only on a fractional step, shown as «٫»", async () => {
    const seen = vi.fn();
    render(<Field type="number" step={0.1} onValue={seen} />);
    await userEvent.type(box(), "۱٫۵");
    expect(box().value).toBe("۱٫۵");
    expect(seen).toHaveBeenLastCalledWith("1.5");
    cleanup();
    const whole = vi.fn();
    render(<Field type="number" onValue={whole} />);
    await userEvent.type(box(), "1.5");
    expect(whole).toHaveBeenLastCalledWith("15");
  });

  it("takes a minus sign only when negative values are allowed", async () => {
    const seen = vi.fn();
    render(<Field type="number" min={0} onValue={seen} />);
    await userEvent.type(box(), "-5");
    expect(seen).toHaveBeenLastCalledWith("5");
    cleanup();
    const signed = vi.fn();
    render(<Field type="number" onValue={signed} />);
    await userEvent.type(box(), "-5");
    expect(signed).toHaveBeenLastCalledWith("-5");
  });

  it("flags a value outside min and max", async () => {
    render(<Field type="number" min={1} max={100} onValue={vi.fn()} />);
    await userEvent.type(box(), "۱۵۰");
    expect(box().validity.valid).toBe(false);
    await userEvent.clear(box());
    await userEvent.type(box(), "۵۰");
    expect(box().validity.valid).toBe(true);
  });

  it("shows a value from the server in Persian digits", () => {
    render(<Field type="number" initial="2500" onValue={vi.fn()} />);
    expect(box().value).toBe("۲۵۰۰");
  });

  it("turns the separators of several typed ids into single spaces", async () => {
    const seen = vi.fn();
    render(<Field type="number" multiple onValue={seen} />);
    await userEvent.type(box(), "۱۲۳, ۴۵۶");
    expect(seen).toHaveBeenLastCalledWith("123 456");
  });
});

describe("TextInput for left-to-right text", () => {
  it("turns typed Persian digits into English ones in a link or code", async () => {
    const seen = vi.fn();
    render(<Field ltr onValue={seen} />);
    await userEvent.type(box(), "OFF۲۰");
    expect(box().value).toBe("OFF20");
    expect(seen).toHaveBeenLastCalledWith("OFF20");
  });

  it("leaves a password exactly as typed", async () => {
    const seen = vi.fn();
    render(<Field type="password" ltr onValue={seen} label="گذرواژه" />);
    await userEvent.type(document.querySelector("input[type=password]") as HTMLInputElement, "۱۲۳abc");
    expect(seen).toHaveBeenLastCalledWith("۱۲۳abc");
  });

  it("leaves ordinary Persian text with its digits", async () => {
    const seen = vi.fn();
    render(<Field onValue={seen} />);
    await userEvent.type(box(), "پلن ۳۰ روزه");
    expect(seen).toHaveBeenLastCalledWith("پلن ۳۰ روزه");
  });
});

describe("MoneyInput", () => {
  it("echoes the grouped amount in Persian digits and keeps English digits in the value", async () => {
    const seen = vi.fn();
    function Money() {
      const [value, setValue] = useState("");
      return (
        <MoneyInput
          label="مبلغ"
          value={value}
          onChange={(next) => {
            setValue(next);
            seen(next);
          }}
        />
      );
    }
    render(<Money />);
    await userEvent.type(screen.getByRole("textbox", { name: /مبلغ/ }), "۱۵۰٬۰۰۰");
    expect(seen).toHaveBeenLastCalledWith("150000");
    expect(screen.getByText(/۱۵۰٬۰۰۰ تومان/)).toBeTruthy();
  });
});
