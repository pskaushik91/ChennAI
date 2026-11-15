// The message list: the empty state offers suggestions; each message kind renders as itself.
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";

import { MessageList } from "./MessageList";
import type { ChatMessage } from "../types";

afterEach(cleanup);
// jsdom implements no layout, so it has no scrolling methods; the list calls both.
Element.prototype.scrollTo = vi.fn();
Element.prototype.scrollIntoView = vi.fn();

function setup(messages: ChatMessage[], onSuggestion = vi.fn()) {
  render(<MessageList messages={messages} scrollKey={messages}
                      answerArrived={{ current: false }} onSuggestion={onSuggestion} />);
  return onSuggestion;
}

test("an empty conversation offers suggestions that submit", async () => {
  const onSuggestion = setup([]);
  await userEvent.click(screen.getByRole("button", { name: "Which counterparties do you have data on?" }));
  expect(onSuggestion).toHaveBeenCalledWith("Which counterparties do you have data on?");
});

test("user, pending and error messages render by kind", () => {
  setup([
    { id: "1", kind: "user", text: "What is our NSE?" },
    { id: "2", kind: "error", text: "The assistant is unreachable." },
    { id: "3", kind: "pending", stage: "classifying" },
  ]);
  expect(screen.getByText("What is our NSE?")).toBeTruthy();
  expect(screen.getByText(/The assistant is unreachable\./)).toBeTruthy();
  expect(screen.getByText("Classifying the question…")).toBeTruthy();
  expect(screen.queryByText("Ask a counterparty credit risk question")).toBeNull();
});
