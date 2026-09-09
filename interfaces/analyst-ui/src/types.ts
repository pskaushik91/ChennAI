// TypeScript mirror of the chat API contract (platform/contracts/chat.py).

export type DataQuality = "COMPLETE" | "PARTIAL" | "STALE";

export interface ProvenanceItem {
  text?: string | null;
  source_system: string;
  tool: string;
  as_of_date: string;
  data_quality: DataQuality;
}

export interface ErrorState {
  code: string;
  message: string;
}

// P58 — the grounding audit. One record per tool the runtime ACTUALLY invoked, written by the
// code that made the call rather than reported by a model. `tools_used` above stays claim-derived
// ("tools that grounded a claim"); this is the complete ledger, failures included.
export interface ToolCallRecord {
  agent: string;
  tool: string;
  kind: "gateway" | "runtime" | "knowledge";
  arguments: Record<string, unknown>;
  ok: boolean;
  error_code?: string | null;
  duration_ms?: number | null;
}

export interface AgentConsulted {
  agent: string;
  status: "OK" | "PARTIAL" | "FAILED" | "REFUSED";
}

export interface EvaluationCheck {
  name: string;
  passed: boolean;
  detail: string;
}

export type EvaluationStatus =
  | "GROUNDED"
  | "PARTIALLY_GROUNDED"
  | "UNGROUNDED"
  | "NOT_APPLICABLE"
  | "UNAVAILABLE";

// The independent evaluator's verdict. Advisory and display-only: it never alters the answer,
// the data-quality state, or the severity badge. Carries no model or provider name by design.
export interface EvaluationVerdict {
  status: EvaluationStatus;
  tool_call_made: boolean;
  reason: string;
  checks: EvaluationCheck[];
  clarification_suggested?: string | null;
  // The independent model that produced this verdict (P59). The one user-visible model name.
  model?: string | null;
}

// GET /api/v1/models — so the evaluator's model is never hard-coded in UI source (root §4).
export interface ModelsInfo {
  selectable: string[];
  evaluator_enabled: boolean;
  evaluator_model?: string | null;
}

export interface ChatResponse {
  message_markdown: string;
  provenance: ProvenanceItem[];
  source_systems: string[];
  tools_used: string[];
  as_of_date: string | null;
  data_quality: DataQuality | null;
  correlation_id: string;
  severity?: "OK" | "WARNING" | "BREACH" | null;
  warnings: string[];
  limitations: string[];
  error_state?: ErrorState | null;
  tool_calls: ToolCallRecord[];
  agents_consulted: AgentConsulted[];
  evaluation?: EvaluationVerdict | null;
}

export interface ChatTurn {
  role: "user" | "assistant";
  content: string;
}

// Phase 3 (P29): per-agent model selection, sent per request; resets on New chat.
// P61: the authoritative list is `config/models.toml`, served by GET /api/v1/models. These
// constants are only the fallback for when that fetch fails — do not add a model here alone.
export type AgentModel = "gpt-5.4-nano" | "gpt-5.6-luna";
export type AgentModels = Record<string, AgentModel>;

export const MODEL_AGENTS = [
  "orchestrator",
  "nse-stress",
  "limmon",
  "jira",
  "capital-rwa",
  "gsst-hvar",
  "release-notes",
] as const;

export const ALLOWED_MODELS: AgentModel[] = ["gpt-5.4-nano", "gpt-5.6-luna"];
export const DEFAULT_MODEL: AgentModel = "gpt-5.4-nano";

// Phase 3 (P28), revised by P45: one SSE progress event from POST /api/v1/chat/stream.
// Specialists run in parallel, so agent_started/agent_finished pairs interleave arbitrarily.
export interface ProgressEventData {
  stage: string;
  agent?: string | null;
  status?: string | null; // specialist outcome on agent_finished: OK | PARTIAL | FAILED | REFUSED
  correlation_id?: string | null;
  response?: ChatResponse;
}

export interface UserMessage {
  kind: "user";
  text: string;
}

export interface AssistantMessage {
  kind: "assistant";
  response: ChatResponse;
}

// Specialist lifecycle state while a turn is in flight (P45). Several can be "running" at once.
export type AgentProgressState = "running" | "OK" | "PARTIAL" | "FAILED" | "REFUSED";

export interface PendingMessage {
  kind: "pending";
  stage?: string;
  agent?: string | null;
  // Specialist name → its current state. Populated by agent_started/agent_finished.
  agents?: Record<string, AgentProgressState>;
}

// Phase 3: one sidebar conversation (persisted locally, session-scoped).
export interface Conversation {
  id: string;
  title: string;
  messages: ChatMessage[];
  createdAt: number;
}

export interface TransportErrorMessage {
  kind: "error";
  text: string;
}

export type ChatMessage =
  | UserMessage
  | AssistantMessage
  | PendingMessage
  | TransportErrorMessage;
