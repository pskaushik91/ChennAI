// Curated high-level view of the ChennAI architecture for the System Architecture overlay.
//
// The *facts* — tool names, per-agent tool scopes, exposed REST endpoints, tool→endpoint maps,
// ports, tool count — are NOT written here. They come from ./architecture.generated.ts, which
// `scripts/gen_artifacts.py` derives from the MCP registry, the agent specs, and the running
// FastAPI routes. This file holds only the editorial layer: labels, roles, and prose.
//
// So: to change what a block *says*, edit here. To change what it *lists*, change the code and
// run `make gen` — the contract suite fails if the generated file is stale.
//
// Documentation aid (reads nothing from the backend at runtime). All data is fictional demo
// material for "Bank of Madras".
import type { GeneratedService } from "./architecture.generated";
import { AGENT_TOOLS, RETRIEVAL_ENDPOINTS, SERVICES, TOOL_COUNT, TOOL_DOMAINS } from "./architecture.generated";

export interface ArchBlock {
  id: string;
  label: string;
  /** Short chip shown on the block (subsystem/kind). */
  chip?: string;
  /** One-line role shown at the top of the detail panel. */
  summary: string;
  /** Longer description lines for the detail panel. */
  detail: string[];
  /** Optional labelled lists (e.g. tools, endpoints) for the detail panel. */
  lists?: { title: string; items: string[] }[];
  /** Brand accent used for the chip + hover border. */
  accent?: "amber" | "blue" | "purple" | "neutral";
}

export interface ArchLayer {
  id: string;
  /** Row heading shown to the left of the layer. */
  title: string;
  blocks: ArchBlock[];
}

// ---- Sub-agents ------------------------------------------------------------------------------
// Tool lists come from each agent's build_spec(); only the label/role prose is authored here.
interface AgentCopy {
  /** Key into AGENT_TOOLS — the agent's directory name. */
  id: string;
  label: string;
  summary: string;
  detail: string[];
}

const AGENT_COPY: AgentCopy[] = [
  {
    id: "nse-stress",
    label: "NSE / Stress",
    summary: "Counterparty exposure & stress specialist.",
    detail: [
      "Answers Net Stress Exposure (NSE), utilization vs approved limits, intraday moves, and",
      "stress-scenario impacts. Flags WARNING (>85%) and BREACH (>100%) on the USD figure in code;",
      "presents non-USD counterparties as native + USD @ FX rate. The LLM narrates the grounded figures.",
    ],
  },
  {
    id: "limmon",
    label: "LimMon Limits",
    summary: "Limit hierarchy & breach specialist.",
    detail: [
      "Reports the entity → sub-entity → product limit hierarchy, hard/soft classification, breach",
      "severity, expiries, approving authorities, and the limit-change audit history across counterparties.",
    ],
  },
  {
    id: "jira",
    label: "JIRA",
    summary: "Delivery / work-tracking specialist.",
    detail: [
      "Answers on tickets, epics, sprints, and blockers, and can read Confluence-style documents",
      "(with comments) from the work-management system.",
    ],
  },
  {
    id: "capital-rwa",
    label: "Capital & RWA",
    summary: "Capital adequacy & RWA specialist.",
    detail: [
      "Reports RWA by category, desk-level RWA, and quarter-over-quarter movement drivers, plus capital",
      "ratios (CET1 / Tier 1 / Total) against Basel reference minimums, and a bounded query surface.",
      "Presents figures, never verdicts.",
    ],
  },
  {
    id: "gsst-hvar",
    label: "GSST / HVAR",
    summary: "Market-risk (HVAR / GSST) specialist.",
    detail: [
      "Reports Historical Value-at-Risk per portfolio and GSST stressed-P&L aggregates by scenario,",
      "and can consult stress-scenario definitions for context.",
    ],
  },
  {
    id: "release-notes",
    label: "Release Notes",
    summary: "Release-notes / changelog specialist.",
    detail: [
      "Compiles release contents, changelogs, and known issues from linked delivery data, and can",
      "read the published release-notes / runbook documents.",
    ],
  },
];

const SUB_AGENTS: ArchBlock[] = AGENT_COPY.map((agent) => ({
  id: `agent-${agent.id}`,
  label: agent.label,
  chip: "sub-agent",
  accent: "blue",
  summary: agent.summary,
  detail: agent.detail,
  lists: [{ title: "Tools it can call", items: AGENT_TOOLS[agent.id] ?? [] }],
}));

// ---- Source systems --------------------------------------------------------------------------
// Endpoints, tool maps, and ports come from the services themselves; label/role prose is authored.
interface ServiceCopy {
  /** Key into SERVICES — the canonical source_system_id. */
  id: string;
  label: string;
  summary: string;
  detail: string[];
}

const SERVICE_COPY: ServiceCopy[] = [
  {
    id: "madrisk-credit",
    label: "MadRisk Credit",
    summary: "Counterparty credit-exposure platform.",
    detail: [
      "Authoritative for NSE, approved limits, utilization, collateral, PFE/MtM, and intraday —",
      "with native booking currency + FX provenance alongside the USD figures.",
    ],
  },
  {
    id: "stress-analyzer",
    label: "Stress Analyzer",
    summary: "Stress-scenario catalogue & results.",
    detail: ["Scenario definitions/parameters and stressed results that reconcile to base exposure."],
  },
  {
    id: "lms",
    label: "LimMon",
    summary: "Limit Management System.",
    detail: ["Limit hierarchy, utilization, hard/soft breach status, expiries, and change audit."],
  },
  {
    id: "marina",
    label: "Marina Data",
    summary: "Market-risk & capital platform.",
    detail: [
      "HVAR, GSST, RWA (category + desk + movement), capital ratios, a query surface, and the",
      "FX mid-rate reporting series (USD per quote currency).",
    ],
  },
  {
    id: "atlas-lineage",
    label: "Atlas / Lineage",
    summary: "Metadata & lineage governance.",
    detail: [
      "Definitions, entity/alias resolution, field-level lineage, data-quality, and variance inputs,",
      "plus the enriched-universe graph (desks, documents, currencies, FX feed). Also the source that",
      "Atlatica ingests to build its knowledge graph.",
      "The lineage.get_metadata tool federates definitions, lineage, data-quality, and entity mappings",
      "in one call. The catalogue/graph endpoints feed Atlatica ingestion offline; that knowledge reaches",
      "answers through the Atlatica Retrieval service (8200), which the orchestrator queries to enrich responses.",
    ],
  },
  {
    id: "work-management",
    label: "JIRA / Confluence",
    summary: "Work-tracking & documents.",
    detail: ["Issues, epics, sprints, releases, and Confluence-style documents + comments."],
  },
];

const service = (id: string): GeneratedService | undefined => SERVICES[id];

const SOURCE_SYSTEMS: ArchBlock[] = SERVICE_COPY.map((copy) => {
  const svc = service(copy.id);
  return {
    id: `svc-${copy.id}`,
    label: copy.label,
    chip: svc ? String(svc.port) : undefined,
    accent: "amber" as const,
    summary: copy.summary,
    detail: copy.detail,
    lists: [
      { title: "REST endpoints exposed", items: svc?.endpoints ?? [] },
      { title: "Gateway tool → endpoint", items: svc?.toolMap ?? [] },
    ],
  };
});

// ---- MCP gateway -----------------------------------------------------------------------------
const MCP_BLOCK: ArchBlock = {
  id: "mcp",
  label: "MCP Gateway",
  chip: `${TOOL_COUNT} tools`,
  accent: "purple",
  summary: "The only agent-facing adapter to the source systems.",
  detail: [
    `Wraps the six REST systems as ${TOOL_COUNT} namespaced, schema-validated tools. Enforces per-agent`,
    "scope (domain- and tool-level), returns structured errors, and validates every upstream response —",
    "served identically over both transports (stdio MCP + HTTP).",
  ],
  lists: TOOL_DOMAINS.map((d) => ({
    title: `${d.domain} (${d.sourceSystem})`,
    items: d.actions,
  })),
};

const ORCHESTRATOR_BLOCK: ArchBlock = {
  id: "orchestrator",
  label: "Orchestrator agent",
  chip: "coordinator",
  accent: "purple",
  summary: "The single voice you talk to.",
  detail: [
    "Handles conversation directly and, for data questions, routes to specialist sub-agents,",
    "resolves entities, and synthesizes ONE grounded answer with provenance. Aware of every tool",
    "(full catalogue scope) but calls them only through the specialists when data is needed.",
    "Every tool call it and its specialists make is recorded as it happens — tool, arguments,",
    "outcome — and shown in the Grounding audit behind each answer's Provenance section.",
  ],
};

const EVALUATOR_BLOCK: ArchBlock = {
  id: "evaluator",
  label: "Grounding evaluator",
  chip: "independent check",
  accent: "purple",
  summary: "Audits every turn against the runtime's own record of what it called.",
  detail: [
    "Reads the recorded tool-call ledger for a finished turn — not the model's account of it.",
    "Most checks are computed in CODE, so they are facts: a tool ran, claims carry provenance,",
    "every claim's tool is in the ledger, failures are admitted. A separate model on a different",
    "provider judges only what code cannot — whether the arguments match what you asked. A failed",
    "code check caps the verdict regardless of the model's opinion, and the verdict is advisory:",
    "it never changes the answer, its data-quality state, or its badges. If the model cannot be",
    "reached, the code checks still stand.",
  ],
  lists: [
    {
      title: "What it checks",
      items: [
        "A real tool call was made, with its arguments recorded",
        "The name you typed was resolved to a canonical entity",
        "Every claim carries a source system, tool and as-of date",
        "Every claim's tool appears in the recorded ledger",
        "Any failed data lookup is admitted as a limitation",
        "The arguments match your question (independent model)",
      ],
    },
  ],
};

const UI_BLOCK: ArchBlock = {
  id: "ui",
  label: "Chat UI",
  chip: "analyst-ui",
  accent: "neutral",
  summary: "The browser chat application.",
  detail: [
    "React + TypeScript chat client. Talks only to the public ChennAI API; renders the grounded",
    "answer with its provenance, badges, and streaming progress. Holds no business logic.",
  ],
};

// ---- Atlatica retrieval — a side knowledge layer agents consult directly for meaning ---------
export const ATLATICA_BLOCK: ArchBlock = {
  id: "atlatica",
  label: "Atlatica Retrieval",
  chip: "knowledge",
  accent: "purple",
  summary: "Semantic knowledge & lineage layer.",
  detail: [
    "Definitions, entity resolution, and multi-hop data lineage over a knowledge graph ingested from",
    "Atlas — including desks, documents, currencies, and the FX feed, with RAGi semantic search and",
    "AI-variance flags. Provides meaning/context (not live figures); consulted alongside the MCP tools.",
    "The orchestrator queries it via LLM-callable knowledge tools to enrich answers with definitions,",
    "lineage, and data-quality — and, on request, data-quality anomalies — crediting Atlatica in provenance.",
  ],
  lists: [{ title: "REST endpoints exposed", items: RETRIEVAL_ENDPOINTS }],
};

export const ARCH_LAYERS: ArchLayer[] = [
  { id: "layer-ui", title: "Interface", blocks: [UI_BLOCK] },
  { id: "layer-orchestrator", title: "Orchestration", blocks: [ORCHESTRATOR_BLOCK, EVALUATOR_BLOCK] },
  { id: "layer-agents", title: "Specialist sub-agents", blocks: SUB_AGENTS },
  { id: "layer-mcp", title: "Tool gateway", blocks: [MCP_BLOCK] },
  { id: "layer-services", title: "Source systems", blocks: SOURCE_SYSTEMS },
];
