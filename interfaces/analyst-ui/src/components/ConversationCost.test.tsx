import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import type { ChatMessage, ConversationCost as Cost } from "../types";
import { ConversationCost, formatUsd, latestCost } from "./ConversationCost";

afterEach(cleanup);

const COST: Cost = {
  total_usd: 0.01834,
  complete: true,
  by_model: [
    { model: "meta/muse-ember-1.1", usd: 0.0161, calls: 14 },
    { model: "deepseek/deepseek-v4.1-flash-1214", usd: 0.00224, calls: 2 },
  ],
};

test("formats under $1 to four decimals and from $1 to two", () => {
  expect(formatUsd(0.01834)).toBe("$0.0183");
  expect(formatUsd(0)).toBe("$0.0000");
  expect(formatUsd(0.99999)).toBe("$1.00");
  expect(formatUsd(12.345)).toBe("$12.35");
  expect(formatUsd(1234.5)).toBe("$1,234.50");
});

test("shows the total, small and labelled", () => {
  render(<ConversationCost cost={COST} />);
  expect(screen.getByRole("button", { name: /API cost \$0\.0183/ })).toBeTruthy();
});

test("a conversation with no recorded cost shows a dash, never $0", () => {
  render(<ConversationCost cost={null} />);
  const btn = screen.getByRole("button", { name: /API cost/ });
  expect(btn.textContent).toContain("—");
  expect(btn.textContent).not.toContain("$");
});

test("an incomplete total is marked with + and says why", () => {
  render(<ConversationCost cost={{ ...COST, complete: false }} />);
  const btn = screen.getByRole("button", { name: /API cost/ });
  expect(btn.textContent).toContain("$0.0183+");
  fireEvent.focus(btn);
  expect(screen.getByRole("tooltip").textContent).toMatch(/not reported/i);
});

test("hover shows what it covers and the breakdown by model", () => {
  render(<ConversationCost cost={COST} />);
  const btn = screen.getByRole("button", { name: /API cost/ });
  expect(screen.queryByRole("tooltip")).toBeNull();
  fireEvent.mouseEnter(btn.parentElement!);
  const tip = screen.getByRole("tooltip");
  expect(tip.textContent).toContain(
    "Total API cost of this conversation: every model call, including the grounding evaluator, as billed by OpenRouter.",
  );
  const rows = screen.getAllByRole("listitem").map((li) => li.textContent);
  expect(rows).toEqual(["meta/muse-ember-1.1$0.0161", "deepseek/deepseek-v4.1-flash-1214$0.0022"]);
  expect(btn.getAttribute("aria-describedby")).toBe(tip.id);
  fireEvent.mouseLeave(btn.parentElement!);
  expect(screen.queryByRole("tooltip")).toBeNull();
});

test("keyboard: focus opens it, Escape and blur close it", () => {
  render(<ConversationCost cost={COST} />);
  const btn = screen.getByRole("button", { name: /API cost/ });
  fireEvent.focus(btn);
  expect(screen.getByRole("tooltip")).toBeTruthy();
  fireEvent.keyDown(btn, { key: "Escape" });
  expect(screen.queryByRole("tooltip")).toBeNull();
  fireEvent.focus(btn);
  fireEvent.blur(btn);
  expect(screen.queryByRole("tooltip")).toBeNull();
});

test("latestCost reads the newest answer that carries one", () => {
  const answer = (cost: Cost | null | undefined): ChatMessage => ({
    id: crypto.randomUUID(), kind: "assistant",
    response: { message_markdown: "x", correlation_id: "c", conversation_cost: cost },
  } as ChatMessage);
  const user = { id: "u", kind: "user", text: "q" } as ChatMessage;
  expect(latestCost([])).toBeNull();
  expect(latestCost([user, answer(undefined)])).toBeNull(); // stored before the feature
  const older = { ...COST, total_usd: 0.001 };
  expect(latestCost([answer(older), user, answer(COST)])?.total_usd).toBe(0.01834);
  // An answer without a figure (memory down) keeps the last known total rather than blanking it.
  expect(latestCost([answer(COST), answer(null)])?.total_usd).toBe(0.01834);
});
