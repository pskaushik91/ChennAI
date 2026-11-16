import { AGENT_LABELS } from "../roster.generated";
import type { AgentConfigStamp } from "../types";

/**
 * Marks an answer produced under saved Agent Canvas edits (P81): the configuration revision on the
 * chip, and which agents were edited in its accessible description. Shown on conversational
 * answers too, which have no provenance block. Names no model. When the saved configuration
 * switched the grounding evaluator off (P83), the chip says so: that answer had no audit.
 */
export function ConfigStamp({ stamp, id }: { stamp: AgentConfigStamp; id: string }) {
  const labels = stamp.edited_agents.map((a) => AGENT_LABELS[a] ?? a);
  const description = [labels.length ? `Edited agents: ${labels.join(", ")}.` : "",
                       stamp.evaluator_disabled ? "The grounding evaluator is switched off." : ""]
    .filter(Boolean).join(" ");
  const describedBy = `${id}-agents`;
  return (
    <p className="config-stamp" role="note" aria-describedby={describedBy}>
      Custom agent configuration · rev {stamp.revision}
      {stamp.evaluator_disabled && " · grounding check off"}
      <span id={describedBy} className="visually-hidden">{description}</span>
    </p>
  );
}
