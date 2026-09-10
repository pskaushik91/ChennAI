// Component tests for the provenance panel's collapsed-by-default behaviour.
//
// The panel used to open expanded, which made it taller than the answer it grounded. It now starts
// closed — but UI requirement 4 forbids hiding provenance outright, so what these tests really pin
// is that the collapsed header still states where the figures came from.
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test } from "vitest";

import { ProvenanceBlock } from "./ProvenanceBlock";
import type { ChatResponse } from "../types";

afterEach(cleanup);

function response(over: Partial<ChatResponse> = {}): ChatResponse {
  return {
    message_markdown: "NSE is $2.1B.",
    provenance: [
      {
        text: "NSE for Zenith Capital is $2.1B",
        source_system: "madrisk-credit",
        tool: "credit_risk.get_nse",
        as_of_date: "2026-03-31",
        data_quality: "COMPLETE",
      },
    ],
    source_systems: ["madrisk-credit", "lms"],
    tools_used: ["credit_risk.get_nse"],
    as_of_date: "2026-03-31",
    data_quality: "COMPLETE",
    correlation_id: "cid-123",
    warnings: [],
    limitations: [],
    ...over,
  } as ChatResponse;
}

function toggle() {
  return screen.getByRole("button", { name: /Provenance/ });
}

test("starts collapsed, with the detail grid absent from the DOM", () => {
  render(<ProvenanceBlock response={response()} />);
  expect(toggle().getAttribute("aria-expanded")).toBe("false");
  expect(document.querySelector(".provenance-body")).toBeNull();
  expect(screen.queryByText("Correlation ID")).toBeNull();
});

test("collapsed, the header still states source, as-of and data quality", () => {
  render(<ProvenanceBlock response={response()} />);
  const digest = document.querySelector(".provenance-digest")!;
  expect(digest.textContent).toBe("madrisk-credit, lms · 2026-03-31 · COMPLETE");
});

test("the header names itself as a control rather than showing a bare caret", async () => {
  render(<ProvenanceBlock response={response()} />);
  expect(document.querySelector(".provenance-expand")!.textContent).toContain("Show details");
  await userEvent.click(toggle());
  expect(document.querySelector(".provenance-expand")!.textContent).toContain("Hide details");
});

test("expanding reveals the grid and every claim card; collapsing hides them again", async () => {
  render(<ProvenanceBlock response={response()} />);
  await userEvent.click(toggle());

  expect(toggle().getAttribute("aria-expanded")).toBe("true");
  expect(screen.getByText("Correlation ID")).toBeTruthy();
  expect(screen.getByText("cid-123")).toBeTruthy();
  expect(screen.getByText("NSE for Zenith Capital is $2.1B")).toBeTruthy();
  // The digest would only repeat the grid a few pixels above it.
  expect(document.querySelector(".provenance-digest")).toBeNull();

  await userEvent.click(toggle());
  expect(document.querySelector(".provenance-body")).toBeNull();
  expect(document.querySelector(".provenance-digest")).toBeTruthy();
});

test("a turn with no source data says so rather than showing an empty digest", () => {
  // A FAILED turn: tools ran, nothing came back. The block still renders (the audit is the point).
  render(
    <ProvenanceBlock
      response={response({
        provenance: [],
        source_systems: [],
        as_of_date: null,
        data_quality: null,
        tool_calls: [
          {
            agent: "nse-stress",
            tool: "credit_risk.get_nse",
            kind: "gateway",
            arguments: { counterparty_id: "CP-0001" },
            ok: false,
            error_code: "UPSTREAM_UNAVAILABLE",
          },
        ],
      })}
    />,
  );
  expect(document.querySelector(".provenance-digest")!.textContent).toBe("No source data");
});

test("the audit opens from the collapsed panel, and its button announces the dialog", async () => {
  render(<ProvenanceBlock response={response()} />);
  const btn = screen.getByRole("button", { name: "View grounding audit" });
  expect(btn.getAttribute("aria-haspopup")).toBe("dialog");

  await userEvent.click(btn);
  expect(screen.getByLabelText("Grounding audit")).toBeTruthy();
  // Opening the audit must not have expanded the inline panel — they are separate controls (P58).
  expect(toggle().getAttribute("aria-expanded")).toBe("false");
});
