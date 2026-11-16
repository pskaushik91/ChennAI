// A hand-built GET /api/v1/agents payload for the canvas component tests. Deliberately avoids any
// text matching the leak pattern the tests assert against (e.g. no "risk-weighted").
import { AGENT_LABELS, MODEL_AGENTS } from "../../roster.generated";
import type { AgentCanvasResponse, AgentNode } from "../../types";

function specialist(name: string, label: string, tools: AgentNode["tools"]): AgentNode {
  return {
    name, label, kind: "specialist", purpose: `${label} questions`,
    default_model: "model-alpha", model_editable: true,
    prompt_sections: [
      { id: "role", label: "Role", text: `${label} specialist`, editable: true, max_chars: 200 },
      { id: "goal", label: "Goal", text: `Answer ${label} questions.`, editable: true, max_chars: 900 },
      { id: "out_of_scope", label: "Out of scope", text: "Everything else.", editable: true, max_chars: 300 },
    ],
    locked_rules: ["Fetch with a tool before stating any figure.", "Never approve a limit change."],
    max_extra_instructions: 5, max_extra_instruction_chars: 240, tools, keywords: [name], max_iters: 5, max_iters_limit: 8,
    enabled_editable: true, timeout_seconds: 90,
    override: null, modified: false,
  };
}

const runtime: AgentNode["tools"] = [
  { name: "resolve_counterparty", kind: "runtime", source_system: null, description: "Resolve a name." },
  { name: "calculate", kind: "runtime", source_system: null, description: "Evaluate an expression." },
];

// One gateway tool for two specialists; the roster itself comes from the generated file, never a
// hand-written list (tests/structure/test_roster.py).
const GATEWAY: Record<string, AgentNode["tools"]> = {
  "nse-stress": [{ name: "credit_risk.get_nse", kind: "gateway", source_system: "MadRisk", description: "Get NSE." }],
  limmon: [{ name: "limits.get_breaches", kind: "gateway", source_system: "LimMon", description: "List breaches." }],
};

const SPECIALISTS = MODEL_AGENTS.filter((name) => name !== "orchestrator").map((name) =>
  specialist(name, AGENT_LABELS[name], [...(GATEWAY[name] ?? []), ...runtime]));

export const CANVAS: AgentCanvasResponse = {
  revision: 0, writable: false, store_available: true, correlation_id: "c-1", adjusted_agents: [],
  selectable_models: ["model-alpha", "model-beta"],
  nodes: [
    {
      name: "orchestrator", label: "Orchestrator", kind: "orchestrator", purpose: "Routes each turn.",
      default_model: "model-alpha", model_editable: true,
      prompt_sections: [
        { id: "conversation", label: "Conversation persona", text: "You are ChennAI.", editable: true, max_chars: 600 },
        { id: "router", label: "Router", text: "You triage one user turn.", editable: false, max_chars: 25 },
      ],
      locked_rules: ["Use every figure exactly as written."], max_extra_instructions: 0, max_extra_instruction_chars: 0,
      tools: [{ name: "atlatica_get_lineage", kind: "knowledge", source_system: "Atlatica", description: "Trace a figure." }],
      keywords: [], max_iters: null, max_iters_limit: null, enabled_editable: false,
      timeout_seconds: null, override: null, modified: false,
    },
    ...SPECIALISTS,
    {
      name: "evaluator", label: "Grounding evaluator", kind: "evaluator", purpose: "Audits answers.",
      default_model: "audit-model", model_editable: false,
      prompt_sections: [{ id: "system", label: "Audit prompt", text: "You audit one aspect.", editable: false, max_chars: 21 }],
      locked_rules: [], max_extra_instructions: 0, max_extra_instruction_chars: 0, tools: [], keywords: [], max_iters: null,
      max_iters_limit: null, enabled_editable: true, timeout_seconds: 60, override: null, modified: false,
    },
  ],
};
