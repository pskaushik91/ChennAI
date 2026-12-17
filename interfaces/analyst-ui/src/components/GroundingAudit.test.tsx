import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test, vi } from "vitest";
import { GroundingAudit } from "./GroundingAudit";
import { ProvenanceBlock } from "./ProvenanceBlock";
import { readGrounding } from "../verdict";
import type { ChatResponse } from "../types";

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
    source_systems: ["madrisk-credit"],
    tools_used: ["credit_risk.get_nse"],
    as_of_date: "2026-03-31",
    data_quality: "COMPLETE",
    correlation_id: "cid-123",
    warnings: [],
    limitations: [],
    tool_calls: [
      { agent: "orchestrator", tool: "resolve_counterparty", kind: "runtime",
        arguments: { name: "Zenith" }, ok: true },
      { agent: "nse-stress", tool: "credit_risk.get_nse", kind: "gateway",
        arguments: { counterparty_id: "CP-0001", as_of_date: "2026-03-31" }, ok: true },
      { agent: "limmon", tool: "limits.get_breaches", kind: "gateway",
        arguments: { entity_id: "E-77" }, ok: false, error_code: "UPSTREAM_UNAVAILABLE" },
    ],
    agents_consulted: [
      { agent: "nse-stress", status: "OK" },
      { agent: "limmon", status: "FAILED" },
    ],
    evaluation: {
      status: "GROUNDED",
      tool_call_made: true,
      reason: "Tools were called with the counterparty named in the question.",
      checks: [{ name: "entity_resolved", passed: true, detail: "Zenith resolved to CP-0001." }],
      clarification_suggested: null,
    },
    ...over,
  };
}

describe("GroundingAudit", () => {
  test("shows every tool call in order, with its arguments and outcome", () => {
    render(<GroundingAudit response={response()} onClose={() => {}} />);
    const tools = Array.from(document.querySelectorAll(".audit-call-tool")).map((n) => n.textContent);
    expect(tools).toEqual(["resolve_counterparty", "credit_risk.get_nse", "limits.get_breaches"]);

    const args = Array.from(document.querySelectorAll(".audit-call-args")).map((n) => n.textContent);
    expect(args[0]).toContain("name=Zenith");
    expect(args[1]).toContain("counterparty_id=CP-0001");
    expect(args[1]).toContain("as_of_date=2026-03-31");

    // A failure is shown as a failure, with its code — never quietly omitted.
    expect(screen.getByText("UPSTREAM_UNAVAILABLE")).toBeTruthy();
    expect(screen.getByText(/3 calls, 1 failed/)).toBeTruthy();
  });

  test("lists every agent consulted, including one that made no successful call", () => {
    render(<GroundingAudit response={response()} onClose={() => {}} />);
    const names = Array.from(document.querySelectorAll(".audit-agent-name")).map((n) => n.textContent);
    expect(names).toEqual(["nse-stress", "limmon"]);
    expect(screen.getByText("FAILED")).toBeTruthy();
  });

  test("presents the verdict, its checks, and that it is advisory", () => {
    render(<GroundingAudit response={response()} onClose={() => {}} />);
    // Clamped identically to the chip: this fixture has a FAILED specialist.
    expect(screen.getByText("Partially grounded")).toBeTruthy();
    expect(screen.getByText(/counterparty named in the question/)).toBeTruthy();
    expect(screen.getByText("entity resolved")).toBeTruthy();
    expect(screen.getByText(/does not change the response/i)).toBeTruthy();
  });

  test("names the evaluator's model, and nothing else about the provider", () => {
    // P59: the evaluator's model IS shown — an independent check the reader cannot identify
    // does not establish independence. The answering models, the key and the endpoint stay out.
    render(
      <GroundingAudit
        response={response({
          evaluation: { ...response().evaluation!, model: "deepseek/deepseek-v4.1-flash-1214" },
        })}
        onClose={() => {}}
      />,
    );
    expect(screen.getByText("deepseek/deepseek-v4.1-flash-1214")).toBeTruthy();
    expect(screen.getByText(/different provider/i)).toBeTruthy();

    const html = document.body.innerHTML.toLowerCase();
    for (const forbidden of ["muse-ember", "gpt-6", "sk-or-", "sk-proj", "api_key", "bearer ", "openrouter.ai"]) {
      expect(html).not.toContain(forbidden);
    }
  });

  test("falls back to a nameless phrase when the model is unknown", () => {
    render(<GroundingAudit response={response()} onClose={() => {}} />);
    expect(screen.getByText(/a separate model/i)).toBeTruthy();
  });

  test("a turn with no tool calls says so plainly", () => {
    render(
      <GroundingAudit
        response={response({ tool_calls: [], agents_consulted: [], evaluation: null })}
        onClose={() => {}}
      />,
    );
    expect(screen.getByText(/No tools were called for this turn/i)).toBeTruthy();
  });

  test("the evaluator's free prose is length-bounded before it reaches the DOM", () => {
    const flood = "x".repeat(5000);
    render(
      <GroundingAudit
        response={response({
          evaluation: {
            status: "GROUNDED", tool_call_made: true, reason: flood,
            checks: [{ name: "n".repeat(300), passed: true, detail: flood }],
            clarification_suggested: flood,
          },
        })}
        onClose={() => {}}
      />,
    );
    expect(document.querySelector(".audit-reason")!.textContent!.length).toBeLessThan(700);
    expect(document.querySelector(".audit-check-detail")!.textContent!.length).toBeLessThan(300);
  });

  test("a specialist that timed out without calling a tool still exposes its audit", () => {
    // No claims, no tool calls — only a recorded consultation that FAILED. The audit is the only
    // place that story is visible, so the block must render.
    render(
      <ProvenanceBlock
        response={response({
          provenance: [], source_systems: [], as_of_date: null, tool_calls: [],
          limitations: ["The nse-stress specialist did not respond within 90s."],
          agents_consulted: [{ agent: "nse-stress", status: "FAILED" }],
          evaluation: null,
        })}
      />,
    );
    expect(screen.getByText("View grounding audit")).toBeTruthy();
  });

  test("Escape and the close button both close it", async () => {
    const onClose = vi.fn();
    render(<GroundingAudit response={response()} onClose={onClose} />);
    fireEvent.keyDown(document, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
    await userEvent.click(screen.getByLabelText("Close grounding audit"));
    expect(onClose).toHaveBeenCalledTimes(2);
  });

  test("focus moves into the dialog on open", () => {
    render(<GroundingAudit response={response()} onClose={() => {}} />);
    expect(document.activeElement).toBe(screen.getByLabelText("Close grounding audit"));
  });
});

describe("ProvenanceBlock with the audit", () => {
  test("keeps its inline provenance content once expanded", async () => {
    render(<ProvenanceBlock response={response()} />);
    // Collapsed by default now, so the detail is one click away rather than absent.
    await userEvent.click(screen.getByText("Provenance"));
    const block = document.querySelector(".provenance")!;
    expect(block.textContent).toContain("madrisk-credit");
    expect(block.textContent).toContain("credit_risk.get_nse");
    expect(block.textContent).toContain("2026-03-31");
    expect(block.textContent).toContain("cid-123");
  });

  test("the collapse toggle still works alongside the audit button", async () => {
    render(<ProvenanceBlock response={response()} />);
    expect(screen.queryByText("Source systems")).toBeNull();
    await userEvent.click(screen.getByText("Provenance"));
    expect(screen.getByText("Source systems")).toBeTruthy();
    await userEvent.click(screen.getByText("Provenance"));
    expect(screen.queryByText("Source systems")).toBeNull();
  });

  test("the button opens the audit", async () => {
    render(<ProvenanceBlock response={response()} />);
    expect(document.querySelector(".arch-overlay")).toBeNull();
    await userEvent.click(screen.getByText("View grounding audit"));
    expect(screen.getByLabelText("Grounding audit")).toBeTruthy();
  });

  test("renders on a FAILED turn, which has tool calls but no claims", () => {
    // The turn the evaluator exists to check: the system tried, the tool failed. Keyed off
    // provenance alone the block vanished here, hiding the audit exactly when it matters most.
    render(
      <ProvenanceBlock
        response={response({
          provenance: [],
          source_systems: [],
          as_of_date: null,
          tool_calls: [
            { agent: "nse-stress", tool: "credit_risk.get_nse", kind: "gateway",
              arguments: { counterparty_id: "CP-0001" }, ok: false,
              error_code: "UPSTREAM_UNAVAILABLE" },
          ],
        })}
      />,
    );
    expect(screen.getByText("View grounding audit")).toBeTruthy();
  });

  test("renders nothing for a conversational turn, which consulted no one at all", () => {
    // Requirement 9: a greeting carries no provenance. Empty ledger AND empty roster.
    const { container } = render(
      <ProvenanceBlock
        response={response({
          provenance: [], source_systems: [], as_of_date: null, tool_calls: [],
          agents_consulted: [], evaluation: null,
        })}
      />,
    );
    expect(container.innerHTML).toBe("");
  });

  test("closing returns focus to the button that opened it", async () => {
    render(<ProvenanceBlock response={response()} />);
    const trigger = screen.getByText("View grounding audit");
    await userEvent.click(trigger);
    expect(document.activeElement).toBe(screen.getByLabelText("Close grounding audit"));

    await userEvent.click(screen.getByLabelText("Close grounding audit"));
    // Without this the close button unmounts and focus falls to <body>, losing a keyboard
    // user's place entirely.
    expect(document.activeElement).toBe(trigger);
  });

  test("the chip never claims more than the code-computed state supports", () => {
    // The base fixture has a FAILED specialist and a failed tool call. An evaluator saying
    // GROUNDED must not produce a chip that contradicts the badges beside it (P46).
    const { unmount } = render(<ProvenanceBlock response={response()} />);
    expect(screen.getByText("Partially grounded")).toBeTruthy();
    expect(screen.queryByText(/Verified/)).toBeNull();
    unmount();

    const clean = render(
      <ProvenanceBlock
        response={response({
          agents_consulted: [{ agent: "nse-stress", status: "OK" }],
          tool_calls: [
            { agent: "nse-stress", tool: "credit_risk.get_nse", kind: "gateway",
              arguments: { counterparty_id: "CP-0001" }, ok: true },
          ],
        })}
      />,
    );
    expect(screen.getByText("Grounding checked")).toBeTruthy();
    clean.unmount();
  });

  test("a limitation or PARTIAL quality also clamps the chip", () => {
    const { unmount } = render(
      <ProvenanceBlock
        response={response({
          agents_consulted: [{ agent: "nse-stress", status: "OK" }],
          tool_calls: [
            { agent: "nse-stress", tool: "credit_risk.get_nse", kind: "gateway",
              arguments: {}, ok: true },
          ],
          data_quality: "PARTIAL",
          limitations: ["The limmon specialist did not respond."],
        })}
      />,
    );
    expect(screen.getByText("Partially grounded")).toBeTruthy();
    unmount();
  });

  test("shows no chip for a turn with nothing to ground", () => {

    render(
      <ProvenanceBlock
        response={response({
          evaluation: { status: "NOT_APPLICABLE", tool_call_made: false, reason: "n/a", checks: [] },
        })}
      />,
    );
    expect(document.querySelector(".provenance-verdict")).toBeNull();
    // The audit stays reachable even without a verdict.
    // The audit stays reachable even without a verdict.
    expect(screen.getByText("View grounding audit")).toBeTruthy();
  });
});

describe("check provenance (P60)", () => {
  test("labels code-computed checks distinctly from the model's judgement", () => {
    render(
      <GroundingAudit
        response={response({
          agents_consulted: [{ agent: "nse-stress", status: "OK" }],
          tool_calls: [
            { agent: "nse-stress", tool: "credit_risk.get_nse", kind: "gateway",
              arguments: { counterparty_id: "CP-0001" }, ok: true },
          ],
          evaluation: {
            status: "GROUNDED",
            tool_call_made: true,
            reason: "ok",
            model: "deepseek/deepseek-v4.1-flash-1214",
            checks: [
              { name: "tool_called", passed: true, detail: "1 tool call recorded." },
              { name: "claim_provenance", passed: true, detail: "All claims attributed." },
              { name: "arguments_match_question", passed: true, detail: "CP-0001 matches." },
            ],
          },
        })}
        onClose={() => {}}
      />,
    );
    const origins = Array.from(document.querySelectorAll(".audit-check-origin")).map(
      (n) => n.textContent,
    );
    // Two facts, one opinion — and the reader can tell which is which.
    expect(origins).toEqual(["verified in code", "verified in code", "independent model"]);
    // The note spans an <em>, so match the container rather than a single text node.
    expect(document.querySelector(".audit-note")!.textContent).toMatch(
      /verified in code.*computed from the recorded run/is,
    );
  });
});

describe("why it is partially grounded (P87)", () => {
  const clean = {
    agents_consulted: [{ agent: "nse-stress", status: "OK" as const }],
    tool_calls: [
      { agent: "nse-stress", tool: "credit_risk.get_nse", kind: "gateway" as const,
        arguments: { counterparty_id: "CP-0001" }, ok: true },
    ],
  };

  test("a retried calculation no longer lowers the label on its own", () => {
    // The reported case: two failed calculations, every check passed, label read "Partially".
    render(
      <ProvenanceBlock
        response={response({
          ...clean,
          tool_calls: [
            ...clean.tool_calls,
            { agent: "nse-stress", tool: "calculate", kind: "runtime",
              arguments: { expression: "max(x)" }, ok: false, error_code: "CALC_ERROR" },
            { agent: "nse-stress", tool: "calculate", kind: "runtime",
              arguments: { expression: "max(y)" }, ok: true },
          ],
          evaluation: {
            status: "GROUNDED", tool_call_made: true, reason: "Matches the question.",
            checks: [{ name: "calculations_completed", passed: true,
              detail: "1 calculation(s) failed, and each was followed by a successful calculation." }],
          },
        })}
      />,
    );
    expect(screen.getByText("Grounding checked")).toBeTruthy();
  });

  test("every partially grounded reading carries at least one reason", () => {
    const failing = (name: string) => ({
      status: "PARTIALLY_GROUNDED" as const, tool_call_made: true, reason: "r",
      checks: [{ name, passed: false, detail: `${name} failed` }],
    });
    const cases: Partial<ChatResponse>[] = [
      { ...clean, limitations: ["The limmon specialist did not respond."] },
      { ...clean, data_quality: "PARTIAL" },
      { ...clean, data_quality: "STALE" },
      { ...clean, error_state: { code: "INTERNAL_ERROR", message: "Something failed." } },
      { ...clean, agents_consulted: [{ agent: "limmon", status: "FAILED" }] },
      { ...clean, evaluation: failing("calculations_completed") },
      { ...clean, evaluation: failing("arguments_match_question") },
      { ...clean, evaluation: failing("failures_acknowledged") },
      { ...clean, evaluation: { status: "PARTIALLY_GROUNDED", tool_call_made: true,
        reason: "Only the evaluator says so.", checks: [] } },
    ];
    for (const over of cases) {
      const reading = readGrounding(response(over));
      expect(reading.status).toBe("PARTIALLY_GROUNDED");
      expect(reading.concerns.length).toBeGreaterThan(0);
      for (const c of reading.concerns) {
        expect(c.cause.length).toBeGreaterThan(0);
        expect(c.recheck.length).toBeGreaterThan(0);
      }
    }
  });

  test("an answer saved before the calculation check still reads partial if a calculation was never redone", () => {
    // The user's own turn, as stored in localStorage: evaluator GROUNDED, every old check passed,
    // the final ranking calculations failed, and no calculations_completed check exists.
    const calc = (ok: boolean, expression: string) => ({
      agent: "nse-stress", tool: "calculate", kind: "runtime" as const,
      arguments: { expression }, ok, error_code: ok ? null : "CALC_ERROR",
    });
    const stored = (calls: ReturnType<typeof calc>[]) =>
      readGrounding(response({
        ...clean,
        tool_calls: [...clean.tool_calls, ...calls],
        evaluation: { status: "GROUNDED", tool_call_made: true, reason: "ok",
          checks: [{ name: "no_tool_failures", passed: true, detail: "ok" }] },
      }));
    const neverRedone = stored([calc(true, "sum(x)"), calc(false, "max(rise)"), calc(false, "min(fall)"),
      calc(true, "a - b")]);
    expect(neverRedone.status).toBe("PARTIALLY_GROUNDED");
    expect(neverRedone.concerns[0].cause).toMatch(/^1 calculation\(s\) failed/);
    expect(stored([calc(false, "max(x)"), calc(true, "max(y)")]).status).toBe("GROUNDED");
  });

  test("a failed specialist is listed even when another limitation exists", () => {
    const reading = readGrounding(response({
      ...clean,
      limitations: ["The gsst-hvar specialist is switched off."],
      agents_consulted: [{ agent: "nse-stress", status: "OK" }, { agent: "limmon", status: "FAILED" }],
    }));
    expect(reading.concerns.map((c) => c.cause)).toEqual([
      "The answer states a limitation: The gsst-hvar specialist is switched off.",
      "The limmon specialist did not return a result.",
    ]);
  });

  test("a clean turn reads grounded with no reasons", () => {
    expect(readGrounding(response(clean))).toEqual({ status: "GROUNDED", concerns: [] });
  });

  test("the audit explains the label and what to recheck", () => {
    render(
      <GroundingAudit
        response={response({
          ...clean,
          evaluation: {
            status: "PARTIALLY_GROUNDED", tool_call_made: true,
            reason: "The dates queried are month-ends, not quarter-ends.",
            checks: [{ name: "arguments_match_question", passed: false,
              detail: "Queried 2026-04-30 and 2026-05-31, not quarter-ends." }],
          },
        })}
        onClose={() => {}}
      />,
    );
    const why = document.querySelector(".audit-why")!;
    expect(why.textContent).toContain("Why it is not fully grounded (1 reason)");
    expect(why.textContent).toContain("Queried 2026-04-30 and 2026-05-31");
    expect(why.textContent).toContain("What to recheck:");
    expect(why.textContent).toContain("Confirm the counterparties, dates and scenarios");
    // The evaluator's prose is labelled as its opinion, not as the explanation of the label.
    expect(document.querySelector(".audit-reason")!.textContent).toMatch(/^Independent model.s view:/);
  });

  test("a grounded turn says why instead of listing reasons", () => {
    render(<GroundingAudit response={response(clean)} onClose={() => {}} />);
    expect(document.querySelector(".audit-why")).toBeNull();
    expect(screen.getByText(/Every check below passed/)).toBeTruthy();
  });

  test("the chip shows its first reason on hover and opens the audit, returning focus to it", async () => {
    render(<ProvenanceBlock response={response({ ...clean, data_quality: "STALE" })} />);
    const chip = screen.getByRole("button", { name: /Partially grounded, 1 reason/ });
    expect(chip.getAttribute("title")).toContain("marked stale");
    await userEvent.click(chip);
    expect(screen.getByLabelText("Grounding audit")).toBeTruthy();
    await userEvent.click(screen.getByLabelText("Close grounding audit"));
    expect(document.activeElement).toBe(chip);
  });
});
