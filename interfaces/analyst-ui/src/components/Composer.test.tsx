// The composer: Enter sends, Shift+Enter does not, Stop appears only while a turn is in flight.
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";

import { Composer } from "./Composer";

afterEach(cleanup);

function setup(overrides: Partial<React.ComponentProps<typeof Composer>> = {}) {
  const props = { value: "hello", busy: false, onChange: vi.fn(), onSubmit: vi.fn(),
                  onStop: vi.fn(), ...overrides };
  render(<Composer {...props} />);
  return props;
}

test("Enter submits and Shift+Enter does not", async () => {
  const props = setup();
  const box = screen.getByLabelText("Message ChennAI");
  await userEvent.type(box, "{Shift>}{Enter}{/Shift}");
  expect(props.onSubmit).not.toHaveBeenCalled();
  await userEvent.type(box, "{Enter}");
  expect(props.onSubmit).toHaveBeenCalledTimes(1);
});

test("Send is disabled for blank input", () => {
  setup({ value: "   " });
  expect((screen.getByRole("button", { name: "Send" }) as HTMLButtonElement).disabled).toBe(true);
});

test("Stop shows only while busy", async () => {
  const props = setup({ busy: true });
  await userEvent.click(screen.getByRole("button", { name: "Stop generating" }));
  expect(props.onStop).toHaveBeenCalled();
  cleanup();
  setup({ busy: false });
  expect(screen.queryByRole("button", { name: "Stop generating" })).toBeNull();
});
