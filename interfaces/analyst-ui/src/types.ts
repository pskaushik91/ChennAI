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
}

export interface ChatTurn {
  role: "user" | "assistant";
  content: string;
}

// Phase 3 (P29): per-agent model selection, sent per request; resets on New chat.
// Mirrors ALLOWED_MODELS in platform/chennai_platform/shared/config.py — change both together.
// P50 replaced gpt-5.4-mini with gpt-5.6-luna.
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
