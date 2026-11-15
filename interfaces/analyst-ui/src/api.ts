import { API_BASE_DEFAULT } from "./endpoints.generated";
import type {
  AgentCanvasResponse,
  AgentModels,
  ChatResponse,
  ChatTurn,
  ModelsInfo,
  ProgressEventData,
} from "./types";

// The default comes from config/services.toml via `make gen` (P66); VITE_API_BASE_URL overrides it.
const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? API_BASE_DEFAULT;

function buildBody(
  message: string,
  history: ChatTurn[],
  conversationId: string,
  agentModels?: AgentModels,
): string {
  const body: Record<string, unknown> = { message, history, conversation_id: conversationId };
  if (agentModels && Object.keys(agentModels).length > 0) body.agent_models = agentModels;
  return JSON.stringify(body);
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
  agentModels?: AgentModels,
  signal?: AbortSignal,
): Promise<ChatResponse> {
  const resp = await fetch(`${API_BASE}/api/v1/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: buildBody(message, history, conversationId, agentModels),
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
  agentModels: AgentModels | undefined,
  onProgress: (ev: ProgressEventData) => void,
  signal?: AbortSignal,
): Promise<ChatResponse> {
  let resp: Response;
  try {
    resp = await fetch(`${API_BASE}/api/v1/chat/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: buildBody(message, history, conversationId, agentModels),
      signal,
    });
  } catch (e) {
    // A user-initiated Stop must abort — never silently restart on the non-streaming endpoint.
    if ((e as { name?: string })?.name === "AbortError") throw e;
    return sendChat(message, history, conversationId, agentModels, signal);
  }
  if (resp.status === 422) await raiseTransportError(resp); // validation errors are real errors
  if (!resp.ok || !resp.body) {
    return sendChat(message, history, conversationId, agentModels, signal);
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
  return sendChat(message, history, conversationId, agentModels, signal);
}

/** Shown when the API cannot be reached at all; never the browser's own error text. */
export const CANVAS_UNREACHABLE = "The agent configuration is unavailable.";

/**
 * The agent hierarchy for the Agent Canvas (GET /api/v1/agents). Throws an `Error` carrying the
 * error envelope's message on a non-200, or a fixed message when the API cannot be reached —
 * never a raw payload.
 */
export async function fetchAgentCanvas(signal?: AbortSignal): Promise<AgentCanvasResponse> {
  let resp: Response;
  try {
    resp = await fetch(`${API_BASE}/api/v1/agents`, { signal });
  } catch (e) {
    if ((e as { name?: string })?.name === "AbortError") throw e;
    throw new Error(CANVAS_UNREACHABLE);
  }
  if (!resp.ok) await raiseTransportError(resp);
  return (await resp.json()) as AgentCanvasResponse;
}

/**
 * Ask the server to purge a deleted conversation's memory graph (P49).
 *
 * Fire-and-forget by design, and it cannot throw. The caller has already removed the conversation
 * from the sidebar, so there is nothing a failure could usefully change — and an unhandled
 * rejection here would print to the console and break the "zero console errors" assertion that
 * five Playwright specs enforce. Deliberately does NOT use `raiseTransportError`.
 */
/** Which models this deployment runs (P59). Best-effort: the pane degrades to "not configured". */
export async function fetchModelsInfo(): Promise<ModelsInfo | null> {
  try {
    const r = await fetch(`${API_BASE}/api/v1/models`);
    if (!r.ok) return null;
    return (await r.json()) as ModelsInfo;
  } catch {
    return null;
  }
}

export async function deleteConversation(conversationId: string): Promise<void> {
  try {
    await fetch(`${API_BASE}/api/v1/conversations/${encodeURIComponent(conversationId)}`, {
      method: "DELETE",
    });
  } catch {
    /* offline / API down — the conversation is already gone from the user's list */
  }
}
