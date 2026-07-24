// Component tests for the multi-conversation sidebar: switch / new / rename behaviour.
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

test("lists conversations and marks the active one", () => {
  render(
    <Sidebar conversations={conversations} activeId="b" onSelect={() => {}} onNew={() => {}}
             onRename={() => {}} busy={false} />,
  );
  expect(screen.getByText("Goldman NSE check")).toBeTruthy();
  const activeItem = document.querySelector('.conversation-item.active');
  expect(activeItem?.textContent).toContain("RWA movement");
});

test("selecting a conversation switches to it (isolation is the caller's state)", async () => {
  const onSelect = vi.fn();
  render(
    <Sidebar conversations={conversations} activeId="a" onSelect={onSelect} onNew={() => {}}
             onRename={() => {}} busy={false} />,
  );
  await userEvent.click(screen.getByText("RWA movement"));
  expect(onSelect).toHaveBeenCalledWith("b");
});

test("New chat button fires onNew", async () => {
  const onNew = vi.fn();
  render(
    <Sidebar conversations={conversations} activeId="a" onSelect={() => {}} onNew={onNew}
             onRename={() => {}} busy={false} />,
  );
  await userEvent.click(screen.getByRole("button", { name: /New chat/i }));
  expect(onNew).toHaveBeenCalled();
});

test("rename commits on Enter", async () => {
  const onRename = vi.fn();
  render(
    <Sidebar conversations={conversations} activeId="a" onSelect={() => {}} onNew={() => {}}
             onRename={onRename} busy={false} />,
  );
  await userEvent.click(screen.getByRole("button", { name: "Rename Goldman NSE check" }));
  const input = screen.getByRole("textbox", { name: "Conversation title" });
  await userEvent.clear(input);
  await userEvent.type(input, "Renamed thread{Enter}");
  expect(onRename).toHaveBeenCalledWith("a", "Renamed thread");
});
