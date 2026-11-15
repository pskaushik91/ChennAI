import { AGENT_LABELS } from "../roster.generated";
import type { AgentConfigStamp } from "../types";

/**
 * Marks an answer produced under saved Agent Canvas edits (P81): the configuration revision on the
 * chip, and which agents were edited in its accessible description. Shown on conversational
 * answers too, which have no provenance block. Names no model.
 */
export function ConfigStamp({ stamp, id }: { stamp: AgentConfigStamp; id: string }) {
  const labels = stamp.edited_agents.map((a) => AGENT_LABELS[a] ?? a);
  const describedBy = `${id}-agents`;
  return (
    <p className="config-stamp" role="note" aria-describedby={describedBy}>
      Custom agent configuration · rev {stamp.revision}
      <span id={describedBy} className="visually-hidden">
        Edited agents: {labels.join(", ")}.
      </span>
    </p>
  );
}
