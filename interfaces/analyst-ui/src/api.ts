import { API_BASE_DEFAULT } from "./endpoints.generated";
import type {
  AgentCanvasResponse,
  AgentConfigHistoryResponse,
  AgentConfigRevisionResponse,
  AgentOverride,
  ChatResponse,
  ChatTurn,
  ProgressEventData,
} from "./types";

// The default comes from config/services.toml via `make gen` (P66); VITE_API_BASE_URL overrides it.
const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? API_BASE_DEFAULT;

// No `agent_models`: model choice lives in the server-side Agent Canvas configuration (P81). The
// API still accepts the field, for tests and scripts.
function buildBody(message: string, history: ChatTurn[], conversationId: string): string {
  return JSON.stringify({ message, history, conversation_id: conversationId });
}

async function raiseTransportError(resp: Response): Promise<never> {
  let detail = `Request failed (HTTP ${resp.status}).`;
  try {
    const body = await resp.json();
    if (body?.error?.message) detail = body.error.message;
  } catch {
    /* ignore parse errors — keep generic message, never surface raw payloads */
  }
  throw new Error(detail);
}

export async function sendChat(
  message: string,
  history: ChatTurn[],
  conversationId: string,
  signal?: AbortSignal,
): Promise<ChatResponse> {
  const resp = await fetch(`${API_BASE}/api/v1/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: buildBody(message, history, conversationId),
    signal,
  });
  if (!resp.ok && resp.status !== 200) {
    // The API returns structured limitations at 200; other statuses are transport errors.
    await raiseTransportError(resp);
  }
  return (await resp.json()) as ChatResponse;
}

/**
 * Streaming chat (P28): consumes the SSE stream from POST /api/v1/chat/stream, invoking
 * `onProgress` per progress event and resolving with the final ChatResponse. Falls back to
 * the non-streaming endpoint if the stream cannot be established (honest fallback).
 */
export async function sendChatStream(
  message: string,
  history: ChatTurn[],
  conversationId: string,
  onProgress: (ev: ProgressEventData) => void,
  signal?: AbortSignal,
): Promise<ChatResponse> {
  let resp: Response;
  try {
    resp = await fetch(`${API_BASE}/api/v1/chat/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: buildBody(message, history, conversationId),
      signal,
    });
  } catch (e) {
    // A user-initiated Stop must abort — never silently restart on the non-streaming endpoint.
    if ((e as { name?: string })?.name === "AbortError") throw e;
    return sendChat(message, history, conversationId, signal);
  }
  if (resp.status === 422) await raiseTransportError(resp); // validation errors are real errors
  if (!resp.ok || !resp.body) {
    return sendChat(message, history, conversationId, signal);
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let final: ChatResponse | null = null;

  const handleBlock = (block: string) => {
    let data: ProgressEventData | null = null;
    for (const line of block.split("\n")) {
      if (line.startsWith("data: ")) {
        try {
          data = JSON.parse(line.slice(6)) as ProgressEventData;
        } catch {
          data = null; // never surface raw payloads on parse issues
        }
      }
    }
    if (!data) return;
    if (data.stage === "final" && data.response) {
      final = data.response;
    } else {
      onProgress(data);
    }
  };

  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let sep = buffer.indexOf("\n\n");
    while (sep >= 0) {
      handleBlock(buffer.slice(0, sep));
      buffer = buffer.slice(sep + 2);
      sep = buffer.indexOf("\n\n");
    }
  }
  if (buffer.trim()) handleBlock(buffer);

  if (final) return final;
  // Stream ended without a final payload — fall back to the non-streaming endpoint.
  return sendChat(message, history, conversationId, signal);
}

/** Shown when the API cannot be reached at all; never the browser's own error text. */
export const CANVAS_UNREACHABLE = "The agent configuration is unavailable.";

/**
 * The agent hierarchy for the Agent Canvas (GET /api/v1/agents). Throws an `Error` carrying the
 * error envelope's message on a non-200, or a fixed message when the API cannot be reached —
 * never a raw payload.
 */
export function fetchAgentCanvas(signal?: AbortSignal): Promise<AgentCanvasResponse> {
  return readCanvas<AgentCanvasResponse>("/api/v1/agents", signal);
}

/** The saved-configuration revisions, newest first, at most 50 (P82). */
export function fetchAgentHistory(signal?: AbortSignal): Promise<AgentConfigHistoryResponse> {
  return readCanvas<AgentConfigHistoryResponse>("/api/v1/agents/history", signal);
}

/** One revision and the configuration it saved (P82). */
export function fetchAgentRevision(revision: number, signal?: AbortSignal): Promise<AgentConfigRevisionResponse> {
  return readCanvas<AgentConfigRevisionResponse>(`/api/v1/agents/history/${revision}`, signal);
}

async function readCanvas<T>(path: string, signal?: AbortSignal): Promise<T> {
  let resp: Response;
  try {
    resp = await fetch(`${API_BASE}${path}`, { signal });
  } catch (e) {
    if ((e as { name?: string })?.name === "AbortError") throw e;
    throw new Error(CANVAS_UNREACHABLE);
  }
  if (!resp.ok) await raiseTransportError(resp);
  return (await resp.json()) as T;
}

/**
 * Ask the server to purge a deleted conversation's memory graph (P49).
 *
 * Fire-and-forget by design, and it cannot throw. The caller has already removed the conversation
 * from the sidebar, so there is nothing a failure could usefully change — and an unhandled
 * rejection here would print to the console and break the "zero console errors" assertion that
 * five Playwright specs enforce. Deliberately does NOT use `raiseTransportError`.
 */
export async function deleteConversation(conversationId: string): Promise<void> {
  try {
    await fetch(`${API_BASE}/api/v1/conversations/${encodeURIComponent(conversationId)}`, {
      method: "DELETE",
    });
  } catch {
    /* offline / API down — the conversation is already gone from the user's list */
  }
}

/** A refused or failed Agent Canvas write. `status` is the HTTP status (0 when unreachable), so a
 *  409 — someone else saved first — is told apart from every other failure. */
export class AgentConfigWriteError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
    this.name = "AgentConfigWriteError";
  }
}

async function writeCanvas(path: string, init: RequestInit): Promise<AgentCanvasResponse> {
  let resp: Response;
  try {
    resp = await fetch(`${API_BASE}${path}`, init);
  } catch {
    throw new AgentConfigWriteError(CANVAS_UNREACHABLE, 0);
  }
  if (!resp.ok) {
    let message = `Request failed (HTTP ${resp.status}).`;
    try {
      const body = await resp.json();
      if (body?.error?.message) message = body.error.message;
    } catch {
      /* keep the generic message — never surface a raw payload */
    }
    throw new AgentConfigWriteError(message, resp.status);
  }
  return (await resp.json()) as AgentCanvasResponse;
}

const agentPath = (agent: string) => `/api/v1/agents/${encodeURIComponent(agent)}`;

/** Replace one agent's saved edits for every user (P81). Resolves to the new canvas. */
export function saveAgentOverride(
  agent: string,
  override: AgentOverride,
  expectedRevision: number,
): Promise<AgentCanvasResponse> {
  return writeCanvas(agentPath(agent), {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ expected_revision: expectedRevision, override }),
  });
}

/** Drop one agent's saved edits, so it follows the code again. */
export function resetAgent(agent: string, expectedRevision: number): Promise<AgentCanvasResponse> {
  return writeCanvas(`${agentPath(agent)}?expected_revision=${expectedRevision}`, { method: "DELETE" });
}

/** Drop every saved edit. */
export function resetAllAgents(expectedRevision: number): Promise<AgentCanvasResponse> {
  return writeCanvas(`/api/v1/agents?expected_revision=${expectedRevision}`, { method: "DELETE" });
}

/** Save revision `revision`'s configuration again, as a new revision, for every user (P82). */
export function revertAgentConfig(revision: number, expectedRevision: number): Promise<AgentCanvasResponse> {
  return writeCanvas("/api/v1/agents/revert", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ revision, expected_revision: expectedRevision }),
  });
}
