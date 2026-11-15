// The chat contract's types are GENERATED from platform/contracts (T6.4): `make gen` writes
// contract/chat.schema.json, `npm run gen:types` compiles it, and src/contract.test.ts fails when the
// two drift. This file re-exports them and adds only what the UI alone owns.
import type { ChatProgressEvent, ChatResponse, ModelsResponse, Stage } from "./contract.generated";

export type {
  AgentCanvasResponse,
  AgentConsulted,
  AgentNode,
  AgentOverride,
  PromptSection,
  ToolInfo,
  ChatResponse,
  ChatTurn,
  DataQuality,
  ErrorState,
  EvaluationCheck,
  EvaluationStatus,
  EvaluationVerdict,
  ProvenanceItem,
  Stage,
  ToolCallRecord,
} from "./contract.generated";

// GET /api/v1/models — so the evaluator's model is never hard-coded in UI source (root §4).
export type ModelsInfo = ModelsResponse;

// Phase 3 (P29): per-agent model selection, sent per request; resets on New chat.
// P61: the authoritative list is `config/models.toml`, served by GET /api/v1/models. These
// constants are only the fallback for when that fetch fails — do not add a model here alone.
export type AgentModel = "gpt-5.4-nano" | "gpt-5.6-luna";
export type AgentModels = Record<string, AgentModel>;

// The agent list is generated from agents/roster.py (T3.1) — never list the roster here.
export { MODEL_AGENTS } from "./roster.generated";

export const ALLOWED_MODELS: AgentModel[] = ["gpt-5.4-nano", "gpt-5.6-luna"];
export const DEFAULT_MODEL: AgentModel = "gpt-5.4-nano";

// Phase 3 (P28), revised by P45: one SSE progress event from POST /api/v1/chat/stream.
// Specialists run in parallel, so agent_started/agent_finished pairs interleave arbitrarily. The
// `final` event also carries the complete `response`, which the API adds beside the contract's fields.
export type ProgressEventData = ChatProgressEvent & { response?: ChatResponse };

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
  stage?: Stage;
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

// Every message in a conversation carries a stable id, minted when it is created (T6.3) and used
// as its React key. Conversations stored before ids existed get one when they are loaded.
export type ChatMessage = (
  | UserMessage
  | AssistantMessage
  | PendingMessage
  | TransportErrorMessage
) & { id: string };
