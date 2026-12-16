// What reverting to an old revision would change (P82): per agent, each field whose value at that
// revision differs from the current configuration. A field with no saved edit shows the code
// default, so "then" and "now" are always the text the agent would actually run with.
import type { AgentConfigDocument, AgentNode, AgentOverride, RevisionInfo } from "../../types";

export interface FieldChange {
  field: string;
  then: string;
  now: string;
}

export interface AgentChange {
  agent: string;
  label: string;
  fields: FieldChange[];
}

const ACTION_LABEL: Record<RevisionInfo["action"], string> = {
  save: "Saved",
  reset: "Reset",
  reset_all: "Reset all",
  revert: "Reverted",
};

export function actionLabel(action: RevisionInfo["action"]): string {
  return ACTION_LABEL[action];
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "15 Nov 2026 14:02 UTC" — in UTC, as stored, so it reads the same on every machine. */
export function formatWhen(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()} `
    + `${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())} UTC`;
}

function fieldsOf(node: AgentNode, o: AgentOverride | null | undefined): FieldChange[] {
  const value = (field: string, text: string) => ({ field, then: text, now: "" });
  const out = [value("Model", o?.model ?? node.default_model ?? "Not configured")];
  for (const s of node.prompt_sections) {
    if (s.editable) out.push(value(s.label, o?.prompt?.sections?.[s.id] ?? s.text));
  }
  if (node.max_extra_instructions > 0) {
    const extras = o?.prompt?.extra_instructions ?? [];
    out.push(value("Added instructions", extras.length ? extras.map((x) => `• ${x}`).join("\n") : "None"));
  }
  if (node.max_iters_limit != null) {
    out.push(value("Max tool iterations", String(o?.max_iters ?? node.max_iters)));
  }
  if (node.enabled_editable) out.push(value("Enabled", o?.enabled === false ? "Off" : "On"));
  return out;
}

/** The agents, in canvas order, whose configuration at `document` differs from now. */
export function changesSince(nodes: AgentNode[], document: AgentConfigDocument): AgentChange[] {
  const changes: AgentChange[] = [];
  for (const node of nodes) {
    const then = fieldsOf(node, document.agents?.[node.name]);
    const now = fieldsOf(node, node.override);
    const fields = then
      .map((f, i) => ({ field: f.field, then: f.then, now: now[i].then }))
      .filter((f) => f.then !== f.now);
    if (fields.length) changes.push({ agent: node.name, label: node.label, fields });
  }
  return changes;
}
