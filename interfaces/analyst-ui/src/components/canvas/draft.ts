// Draft edits for the Agent Canvas (P81): pure helpers, so the hook and the components share one
// definition of "what would be saved" and "what is wrong with it". The API re-validates everything;
// these exist so the user sees a problem before pressing Save, not after.
import type { AgentNode, AgentOverride } from "../../types";

/** What the editor holds for one agent: every field filled, nothing sparse. */
export interface Draft {
  model: string | null;
  sections: Record<string, string>;
  extras: string[];
  /** Max tool iterations; null follows the code default, NaN is a cleared field (P83). */
  maxIters: number | null;
  /** False switches the agent off; on is the default (P83). */
  enabled: boolean;
}

/**
 * A draft that starts from the agent's saved edits (or its defaults when there are none). A saved
 * model the allowlist no longer contains is left out: the agent already runs on its default, and
 * re-sending it would make the API refuse every later save of this agent.
 */
export function draftFrom(node: AgentNode, selectable: string[]): Draft {
  const o = node.override;
  return {
    model: o?.model && selectable.includes(o.model) ? o.model : null,
    sections: { ...(o?.prompt?.sections ?? {}) },
    extras: [...(o?.prompt?.extra_instructions ?? [])],
    maxIters: o?.max_iters ?? null,
    enabled: o?.enabled !== false,
  };
}

/** The sparse override the API would store: only what differs from the code default. */
export function sparseOverride(node: AgentNode, draft: Draft): AgentOverride {
  const sections: Record<string, string> = {};
  for (const s of node.prompt_sections) {
    const text = draft.sections[s.id];
    if (s.editable && text !== undefined && text.trim() && text.trim() !== s.text.trim()) {
      sections[s.id] = text.trim();
    }
  }
  const extras = draft.extras.map((x) => x.trim()).filter(Boolean);
  const model = draft.model && draft.model !== node.default_model ? draft.model : null;
  const hasPrompt = Object.keys(sections).length > 0 || extras.length > 0;
  const maxIters = node.max_iters_limit != null && draft.maxIters != null
    && draft.maxIters !== node.max_iters ? draft.maxIters : null;
  return {
    model,
    prompt: hasPrompt ? { sections, extra_instructions: extras } : null,
    max_iters: maxIters,
    enabled: node.enabled_editable && !draft.enabled ? false : null,
  };
}

function canonical(o: AgentOverride | null | undefined): string {
  const sections = o?.prompt?.sections ?? {};
  return JSON.stringify({
    model: o?.model ?? null,
    sections: Object.keys(sections).sort().map((k) => [k, sections[k]]),
    extras: o?.prompt?.extra_instructions ?? [],
    maxIters: String(o?.max_iters ?? null), // a cleared field (NaN) is a change to flag
    enabled: o?.enabled ?? null,
  });
}

/** True when saving the draft would change what is stored. */
export function isDirty(node: AgentNode, draft: Draft | undefined): boolean {
  if (!draft) return false;
  return canonical(sparseOverride(node, draft)) !== canonical(node.override ?? null);
}

/** Problems that would make the API refuse the draft; empty when it can be saved. */
export function draftProblems(node: AgentNode, draft: Draft): string[] {
  const problems: string[] = [];
  for (const s of node.prompt_sections) {
    const text = draft.sections[s.id];
    if (text !== undefined && text.trim().length > s.max_chars) {
      problems.push(`${s.label} is over its ${s.max_chars}-character limit.`);
    }
  }
  const extras = draft.extras.map((x) => x.trim()).filter(Boolean);
  if (extras.length > node.max_extra_instructions) {
    problems.push(`At most ${node.max_extra_instructions} added instructions.`);
  }
  if (extras.some((x) => x.length > node.max_extra_instruction_chars)) {
    problems.push(`An added instruction is over its ${node.max_extra_instruction_chars}-character limit.`);
  }
  const limit = node.max_iters_limit;
  if (limit != null && draft.maxIters != null
      && !(Number.isInteger(draft.maxIters) && draft.maxIters >= 1 && draft.maxIters <= limit)) {
    problems.push(`Max tool iterations must be a whole number from 1 to ${limit}.`);
  }
  return problems;
}

/** True when the saved configuration switched this agent off (P83). */
export function isOff(node: AgentNode): boolean {
  return node.override?.enabled === false;
}

/** The model the agent actually answers with: a saved, still-allowed model, else the default. */
export function effectiveModel(node: AgentNode, selectable: string[]): string | null {
  const saved = node.override?.model;
  return saved && selectable.includes(saved) ? saved : node.default_model ?? null;
}
