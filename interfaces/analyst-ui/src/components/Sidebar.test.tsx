// Component tests for the multi-conversation sidebar: switch / new / rename / delete behaviour.
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";

import { Sidebar } from "./Sidebar";
import type { Conversation } from "../types";

afterEach(cleanup);

const conversations: Conversation[] = [
  { id: "a", title: "Goldman NSE check", messages: [], createdAt: 1 },
  { id: "b", title: "RWA movement", messages: [], createdAt: 2 },
];

/** Defaults for every required prop, so each test overrides only what it cares about. */
function setup(overrides: Partial<React.ComponentProps<typeof Sidebar>> = {}) {
  const props = {
    conversations,
    activeId: "a",
    onSelect: () => {},
    onNew: () => {},
    onRename: () => {},
    onDelete: () => {},
    onClearAll: () => {},
    busy: false,
    ...overrides,
  };
  return render(<Sidebar {...props} />);
}

test("lists conversations and marks the active one", () => {
  setup({ activeId: "b" });
  expect(screen.getByText("Goldman NSE check")).toBeTruthy();
  const activeItem = document.querySelector(".conversation-item.active");
  expect(activeItem?.textContent).toContain("RWA movement");
});

test("selecting a conversation switches to it (isolation is the caller's state)", async () => {
  const onSelect = vi.fn();
  setup({ onSelect });
  await userEvent.click(screen.getByText("RWA movement"));
  expect(onSelect).toHaveBeenCalledWith("b");
});

test("New chat button fires onNew", async () => {
  const onNew = vi.fn();
  setup({ onNew });
  await userEvent.click(screen.getByRole("button", { name: /New chat/i }));
  expect(onNew).toHaveBeenCalled();
});

test("rename commits on Enter", async () => {
  const onRename = vi.fn();
  setup({ onRename });
  await userEvent.click(screen.getByRole("button", { name: "Rename Goldman NSE check" }));
  const input = screen.getByRole("textbox", { name: "Conversation title" });
  await userEvent.clear(input);
  await userEvent.type(input, "Renamed thread{Enter}");
  expect(onRename).toHaveBeenCalledWith("a", "Renamed thread");
});

// --- delete (P49) -------------------------------------------------------------------------------

test("every conversation offers a labelled delete control", () => {
  setup();
  expect(screen.getByRole("button", { name: "Delete Goldman NSE check" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Delete RWA movement" })).toBeTruthy();
});

test("clicking delete asks for confirmation instead of deleting", async () => {
  const onDelete = vi.fn();
  setup({ onDelete });
  await userEvent.click(screen.getByRole("button", { name: "Delete Goldman NSE check" }));
  expect(screen.getByRole("group", { name: "Delete Goldman NSE check?" })).toBeTruthy();
  expect(onDelete).not.toHaveBeenCalled();
});

test("confirming deletes exactly that conversation", async () => {
  const onDelete = vi.fn();
  setup({ onDelete });
  await userEvent.click(screen.getByRole("button", { name: "Delete Goldman NSE check" }));
  await userEvent.click(screen.getByRole("button", { name: "Confirm delete Goldman NSE check" }));
  expect(onDelete).toHaveBeenCalledWith("a");
  expect(onDelete).toHaveBeenCalledTimes(1);
});

test("cancelling dismisses the confirm without deleting", async () => {
  const onDelete = vi.fn();
  setup({ onDelete });
  await userEvent.click(screen.getByRole("button", { name: "Delete Goldman NSE check" }));
  await userEvent.click(screen.getByRole("button", { name: "Cancel deleting Goldman NSE check" }));
  expect(onDelete).not.toHaveBeenCalled();
  expect(screen.queryByRole("group")).toBe(null);
  expect(screen.getByText("Goldman NSE check")).toBeTruthy();
});

test("Escape cancels the confirm", async () => {
  const onDelete = vi.fn();
  setup({ onDelete });
  await userEvent.click(screen.getByRole("button", { name: "Delete Goldman NSE check" }));
  await userEvent.keyboard("{Escape}");
  expect(onDelete).not.toHaveBeenCalled();
  expect(screen.queryByRole("group")).toBe(null);
});

test("focus lands on Cancel, never on the destructive button", async () => {
  setup();
  await userEvent.click(screen.getByRole("button", { name: "Delete Goldman NSE check" }));
  expect(document.activeElement).toBe(
    screen.getByRole("button", { name: "Cancel deleting Goldman NSE check" }),
  );
});

test("delete is disabled while a stream is in flight", () => {
  setup({ busy: true });
  const del = screen.getByRole("button", { name: "Delete Goldman NSE check" });
  expect((del as HTMLButtonElement).disabled).toBe(true);
});

test("only one row-level action is open at a time", async () => {
  setup();
  // Opening the confirm, then rename, must leave only the rename input.
  await userEvent.click(screen.getByRole("button", { name: "Delete Goldman NSE check" }));
  expect(screen.queryByRole("group")).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "Rename RWA movement" }));
  expect(screen.queryByRole("group")).toBe(null);
  expect(screen.getByRole("textbox", { name: "Conversation title" })).toBeTruthy();
});

// ---- Clear all chats -------------------------------------------------------------------------
// The one destructive action that is global rather than per-row, so it confirms in a modal instead
// of in a row. Everything else about the confirm contract is the same: `window.confirm` is still
// banned, Cancel is still focused, and Escape is still non-destructive.

/** Opens the clear-all dialog and returns it. */
async function openClearAll() {
  await userEvent.click(screen.getByRole("button", { name: "Clear all chats" }));
  return screen.getByRole("dialog", { name: "Clear all chats" });
}

test("the sidebar offers a clear-all control that announces its dialog", () => {
  setup();
  const btn = screen.getByRole("button", { name: "Clear all chats" });
  expect(btn.getAttribute("aria-haspopup")).toBe("dialog");
});

test("clicking clear all asks for confirmation instead of clearing", async () => {
  const onClearAll = vi.fn();
  setup({ onClearAll });
  const dialog = await openClearAll();
  expect(dialog.textContent).toContain("This will delete all chats.");
  expect(onClearAll).not.toHaveBeenCalled();
});

test("confirming fires onClearAll exactly once", async () => {
  const onClearAll = vi.fn();
  setup({ onClearAll });
  await openClearAll();
  await userEvent.click(screen.getByRole("button", { name: "Delete all chats" }));
  expect(onClearAll).toHaveBeenCalledTimes(1);
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("cancelling dismisses the dialog without clearing", async () => {
  const onClearAll = vi.fn();
  setup({ onClearAll });
  await openClearAll();
  await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
  expect(onClearAll).not.toHaveBeenCalled();
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("Escape cancels the clear-all dialog", async () => {
  const onClearAll = vi.fn();
  setup({ onClearAll });
  await openClearAll();
  await userEvent.keyboard("{Escape}");
  expect(onClearAll).not.toHaveBeenCalled();
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("focus starts on Cancel and returns to the trigger when dismissed", async () => {
  setup();
  const trigger = screen.getByRole("button", { name: "Clear all chats" });
  await openClearAll();
  expect(document.activeElement).toBe(screen.getByRole("button", { name: "Cancel" }));
  await userEvent.keyboard("{Escape}");
  expect(document.activeElement).toBe(trigger);
});

test("clear all is disabled while a stream is in flight", () => {
  setup({ busy: true });
  expect(screen.getByRole("button", { name: "Clear all chats" }).hasAttribute("disabled")).toBe(true);
});

test("opening clear all closes an open row-level confirm", async () => {
  setup();
  await userEvent.click(screen.getByLabelText("Delete Goldman NSE check"));
  expect(screen.getByText("Delete?")).toBeTruthy();
  await openClearAll();
  expect(screen.queryByText("Delete?")).toBeNull();
});
