// Static, curated high-level view of the ChennAI architecture for the System Architecture overlay.
// Mirrors the real system, authored from:
//   - sub-agent tool scopes: agents/<name>/agent.py  build_spec().gateway_tool_names
//   - MCP tools + purposes:  mcp/shared-gateway/gateway_app/registry.py  TOOLS
//   - source-system routes:  services/<svc>/*/main.py
// It is a documentation aid (not live data); keep it in sync when those change. All data is
// fictional demo material for "Bank of Madras".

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

// ---- Sub-agents (agents/<name>/agent.py gateway_tool_names) ----------------------------------
const SUB_AGENTS: ArchBlock[] = [
  {
    id: "agent-nse-stress",
    label: "NSE / Stress",
    chip: "sub-agent",
    accent: "blue",
    summary: "Counterparty exposure & stress specialist.",
    detail: [
      "Answers Net Stress Exposure (NSE), utilization vs approved limits, intraday moves, and",
      "stress-scenario impacts. Flags WARNING (>85%) and BREACH (>100%) on the USD figure in code;",
      "presents non-USD counterparties as native + USD @ FX rate. The LLM narrates the grounded figures.",
    ],
    lists: [
      {
        title: "Tools it can call",
        items: [
          "credit_risk.get_nse",
          "credit_risk.get_exposure_products",
          "credit_risk.list_counterparties",
          "credit_risk.get_utilization_overview",
          "credit_risk.get_intraday",
          "stress.get_scenario",
          "stress.list_scenarios",
          "marina.get_fx_rates",
          "lineage.get_metadata",
        ],
      },
    ],
  },
  {
    id: "agent-limmon",
    label: "LimMon Limits",
    chip: "sub-agent",
    accent: "blue",
    summary: "Limit hierarchy & breach specialist.",
    detail: [
      "Reports the entity → sub-entity → product limit hierarchy, hard/soft classification, breach",
      "severity, expiries, approving authorities, and the limit-change audit history across counterparties.",
    ],
    lists: [
      {
        title: "Tools it can call",
        items: ["limits.get_status", "limits.get_breaches", "limits.get_limit_audit",
                "marina.get_fx_rates", "lineage.get_metadata"],
      },
    ],
  },
  {
    id: "agent-jira",
    label: "JIRA",
    chip: "sub-agent",
    accent: "blue",
    summary: "Delivery / work-tracking specialist.",
    detail: [
      "Answers on tickets, epics, sprints, and blockers, and can read Confluence-style documents",
      "(with comments) from the work-management system.",
    ],
    lists: [
      {
        title: "Tools it can call",
        items: ["work.get_issues", "work.list_documents", "work.get_document", "lineage.get_metadata"],
      },
    ],
  },
  {
    id: "agent-capital-rwa",
    label: "Capital & RWA",
    chip: "sub-agent",
    accent: "blue",
    summary: "Capital adequacy & RWA specialist.",
    detail: [
      "Reports RWA by category, desk-level RWA, and quarter-over-quarter movement drivers, plus capital",
      "ratios (CET1 / Tier 1 / Total) against Basel reference minimums, and a bounded query surface.",
      "Presents figures, never verdicts.",
    ],
    lists: [
      {
        title: "Tools it can call",
        items: ["marina.get_capital", "marina.get_rwa", "marina.get_desk_rwa", "marina.run_query",
                "marina.get_fx_rates", "lineage.get_metadata"],
      },
    ],
  },
  {
    id: "agent-gsst-hvar",
    label: "GSST / HVAR",
    chip: "sub-agent",
    accent: "blue",
    summary: "Market-risk (HVAR / GSST) specialist.",
    detail: [
      "Reports Historical Value-at-Risk per portfolio and GSST stressed-P&L aggregates by scenario,",
      "and can consult stress-scenario definitions for context.",
    ],
    lists: [
      {
        title: "Tools it can call",
        items: ["marina.get_hvar", "marina.get_gsst", "marina.get_desk_rwa", "marina.get_fx_rates",
                "stress.get_scenario", "lineage.get_metadata"],
      },
    ],
  },
  {
    id: "agent-release-notes",
    label: "Release Notes",
    chip: "sub-agent",
    accent: "blue",
    summary: "Release-notes / changelog specialist.",
    detail: [
      "Compiles release contents, changelogs, and known issues from linked delivery data, and can",
      "read the published release-notes / runbook documents.",
    ],
    lists: [
      {
        title: "Tools it can call",
        items: ["work.get_releases", "work.get_issues", "work.list_documents", "work.get_document",
                "lineage.get_metadata"],
      },
    ],
  },
];

// ---- Source systems (services/<svc>/*/main.py routes) ----------------------------------------
const SOURCE_SYSTEMS: ArchBlock[] = [
  {
    id: "svc-madrisk",
    label: "MadRisk Credit",
    chip: "8101",
    accent: "amber",
    summary: "Counterparty credit-exposure platform.",
    detail: [
      "Authoritative for NSE, approved limits, utilization, collateral, PFE/MtM, and intraday —",
      "with native booking currency + FX provenance alongside the USD figures.",
    ],
    lists: [
      {
        title: "REST endpoints exposed",
        items: [
          "GET /api/v1/nse",
          "GET /api/v1/exposure/products",
          "GET /api/v1/exposure/intraday",
          "GET /api/v1/utilization",
          "GET /api/v1/counterparties",
        ],
      },
      {
        title: "Gateway tool → endpoint",
        items: [
          "credit_risk.get_nse → GET /api/v1/nse",
          "credit_risk.get_exposure_products → GET /api/v1/exposure/products",
          "credit_risk.get_intraday → GET /api/v1/exposure/intraday",
          "credit_risk.get_utilization_overview → GET /api/v1/utilization",
          "credit_risk.list_counterparties → GET /api/v1/counterparties",
        ],
      },
    ],
  },
  {
    id: "svc-stress",
    label: "Stress Analyzer",
    chip: "8102",
    accent: "amber",
    summary: "Stress-scenario catalogue & results.",
    detail: ["Scenario definitions/parameters and stressed results that reconcile to base exposure."],
    lists: [
      {
        title: "REST endpoints exposed",
        items: ["GET /api/v1/scenarios", "GET /api/v1/scenarios/{id}", "GET /api/v1/results"],
      },
      {
        title: "Gateway tool → endpoint",
        items: [
          "stress.list_scenarios → GET /api/v1/scenarios",
          "stress.get_scenario → GET /api/v1/results",
        ],
      },
    ],
  },
  {
    id: "svc-limmon",
    label: "LimMon",
    chip: "8103",
    accent: "amber",
    summary: "Limit Management System.",
    detail: ["Limit hierarchy, utilization, hard/soft breach status, expiries, and change audit."],
    lists: [
      {
        title: "REST endpoints exposed",
        items: ["GET /api/v1/limits", "GET /api/v1/limit-audit", "GET /api/v1/breaches"],
      },
      {
        title: "Gateway tool → endpoint",
        items: [
          "limits.get_status → GET /api/v1/limits",
          "limits.get_breaches → GET /api/v1/breaches",
          "limits.get_limit_audit → GET /api/v1/limit-audit",
        ],
      },
    ],
  },
  {
    id: "svc-marina",
    label: "Marina Data",
    chip: "8104",
    accent: "amber",
    summary: "Market-risk & capital platform.",
    detail: [
      "HVAR, GSST, RWA (category + desk + movement), capital ratios, a query surface, and the",
      "FX mid-rate reporting series (USD per quote currency).",
    ],
    lists: [
      {
        title: "REST endpoints exposed",
        items: [
          "GET /api/v1/hvar",
          "GET /api/v1/gsst",
          "GET /api/v1/rwa",
          "GET /api/v1/rwa/desks",
          "GET /api/v1/query",
          "GET /api/v1/fx/rates",
          "GET /api/v1/capital-ratios",
        ],
      },
      {
        title: "Gateway tool → endpoint",
        items: [
          "marina.get_capital → GET /api/v1/capital-ratios",
          "marina.get_hvar → GET /api/v1/hvar",
          "marina.get_gsst → GET /api/v1/gsst",
          "marina.get_rwa → GET /api/v1/rwa",
          "marina.get_desk_rwa → GET /api/v1/rwa/desks",
          "marina.run_query → GET /api/v1/query",
          "marina.get_fx_rates → GET /api/v1/fx/rates",
        ],
      },
    ],
  },
  {
    id: "svc-atlas",
    label: "Atlas / Lineage",
    chip: "8105",
    accent: "amber",
    summary: "Metadata & lineage governance.",
    detail: [
      "Definitions, entity/alias resolution, field-level lineage, data-quality, and variance inputs,",
      "plus the enriched-universe graph (desks, documents, currencies, FX feed). Also the source that",
      "Atlatica ingests to build its knowledge graph.",
      "The lineage.get_metadata tool federates definitions, lineage, data-quality, and entity mappings",
      "in one call. The catalogue/graph endpoints feed Atlatica ingestion offline; that knowledge reaches",
      "answers through the Atlatica Retrieval service (8200), which the orchestrator queries to enrich responses.",
    ],
    lists: [
      {
        title: "REST endpoints exposed",
        items: [
          "GET /api/v1/definitions",
          "GET /api/v1/entity-mappings",
          "GET /api/v1/lineage",
          "GET /api/v1/data-quality",
          "GET /api/v1/domains",
          "GET /api/v1/attributes",
          "GET /api/v1/metadata",
          "GET /api/v1/graph/nodes",
          "GET /api/v1/graph/edges",
        ],
      },
      {
        title: "Gateway tool → endpoint",
        items: [
          "lineage.get_metadata → GET /api/v1/metadata",
          "(/metadata federates definitions + lineage + data-quality + entity-mappings)",
        ],
      },
    ],
  },
  {
    id: "svc-work",
    label: "JIRA / Confluence",
    chip: "8106",
    accent: "amber",
    summary: "Work-tracking & documents.",
    detail: ["Issues, epics, sprints, releases, and Confluence-style documents + comments."],
    lists: [
      {
        title: "REST endpoints exposed",
        items: [
          "GET /api/v1/issues",
          "GET /api/v1/epics/{key}",
          "GET /api/v1/sprints",
          "GET /api/v1/releases",
          "GET /api/v1/documents",
          "GET /api/v1/comments",
        ],
      },
      {
        title: "Gateway tool → endpoint",
        items: [
          "work.get_issues → GET /api/v1/issues",
          "work.get_releases → GET /api/v1/releases",
          "work.list_documents → GET /api/v1/documents",
          "work.get_document → GET /api/v1/documents/{doc_id}",
        ],
      },
    ],
  },
];

// ---- MCP gateway (registry.py TOOLS — 22 namespaced tools, grouped by domain) ----------------
const MCP_BLOCK: ArchBlock = {
  id: "mcp",
  label: "MCP Gateway",
  chip: "22 tools",
  accent: "purple",
  summary: "The only agent-facing adapter to the source systems.",
  detail: [
    "Wraps the six REST systems as 22 namespaced, schema-validated tools. Enforces per-agent scope",
    "(domain- and tool-level), returns structured errors, and validates every upstream response —",
    "served identically over both transports (stdio MCP + HTTP).",
  ],
  lists: [
    {
      title: "credit_risk (MadRisk Credit)",
      items: ["get_nse", "get_exposure_products", "list_counterparties", "get_utilization_overview",
              "get_intraday"],
    },
    { title: "stress (Stress Analyzer)", items: ["list_scenarios", "get_scenario"] },
    { title: "limits (LimMon)", items: ["get_status", "get_breaches", "get_limit_audit"] },
    {
      title: "marina (Marina Data)",
      items: ["get_capital", "get_hvar", "get_gsst", "get_rwa", "get_desk_rwa", "run_query", "get_fx_rates"],
    },
    { title: "work (JIRA/Confluence)", items: ["get_issues", "get_releases", "list_documents", "get_document"] },
    { title: "lineage (Atlas)", items: ["get_metadata"] },
  ],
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
  lists: [
    {
      title: "REST endpoints exposed",
      items: [
        "GET /api/v1/concepts/search",
        "GET /api/v1/entities/resolve",
        "GET /api/v1/concepts/{id}",
        "GET /api/v1/lineage/{id}",
        "GET /api/v1/variance",
      ],
    },
  ],
};

export const ARCH_LAYERS: ArchLayer[] = [
  { id: "layer-ui", title: "Interface", blocks: [UI_BLOCK] },
  { id: "layer-orchestrator", title: "Orchestration", blocks: [ORCHESTRATOR_BLOCK] },
  { id: "layer-agents", title: "Specialist sub-agents", blocks: SUB_AGENTS },
  { id: "layer-mcp", title: "Tool gateway", blocks: [MCP_BLOCK] },
  { id: "layer-services", title: "Source systems", blocks: SOURCE_SYSTEMS },
];
