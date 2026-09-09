import { useRef } from "react";
import { useFocusTrap } from "../hooks/useFocusTrap";
import type { AgentModel, AgentModels, ModelsInfo } from "../types";
import { ALLOWED_MODELS, DEFAULT_MODEL, MODEL_AGENTS } from "../types";

const AGENT_LABELS: Record<string, string> = {
  orchestrator: "Orchestrator",
  "nse-stress": "NSE / Stress",
  limmon: "LimMon Limits",
  jira: "JIRA",
  "capital-rwa": "Capital & RWA",
  "gsst-hvar": "GSST / HVAR",
  "release-notes": "Release Notes",
};

/** Display name for a model id, derived rather than tabulated — a new model in
 *  `config/models.toml` must not need a matching edit here (P61). */
function modelLabel(id: string): string {
  const bare = id.includes("/") ? id.slice(id.indexOf("/") + 1) : id;
  return bare
    .replace(/^gpt-/, "GPT ")
    .replace(/-nano$/, " nano")
    .replace(/-luna$/, " Luna")
    .replace(/-mini$/, " mini");
}

/**
 * Per-agent model selection pane (P29): lists the orchestrator + 6 specialists with the
 * model each runs on. The selection is request-scoped (sent as `agent_models`), held only
 * for the session, and reset by New chat.
 *
 * The grounding evaluator (P58/P59) is listed too, but NOT selectable: it deliberately runs on a
 * different provider so that no model audits itself, and letting it be set to one of the answering
 * models would quietly defeat that. Its name comes from `GET /api/v1/models`, never from a
 * constant here — the model is deployment configuration (root §4).
 */
export function ModelPane({
  models,
  onChange,
  onClose,
  modelsInfo,
}: {
  models: AgentModels;
  onChange: (agent: string, model: AgentModel) => void;
  onClose: () => void;
  modelsInfo?: ModelsInfo | null;
}) {
  const paneRef = useRef<HTMLDivElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);

  // Focus management (WS4): move focus into the pane on open; Esc closes; a focus trap keeps Tab
  // within the dialog. Focus returns to the trigger via onClose in the parent. Shared with the
  // grounding-audit dialog — one implementation, so the two cannot drift apart.
  useFocusTrap(paneRef, onClose, closeRef);

  return (
    <aside
      className="model-pane"
      role="dialog"
      aria-modal="true"
      aria-label="Model selection"
      ref={paneRef}
    >
      <div className="model-pane-head">
        <span className="model-pane-title">Models</span>
        <button
          ref={closeRef}
          className="model-pane-close"
          onClick={onClose}
          aria-label="Close model pane"
        >
          ×
        </button>
      </div>
      <p className="model-pane-note">
        Pick the model each agent runs on for this session. Resets on New chat.
      </p>
      <ul className="model-list">
        {MODEL_AGENTS.map((agent) => {
          const current = models[agent] ?? DEFAULT_MODEL;
          // Server-supplied when available, so the pane cannot drift from config/models.toml.
          const choices = (modelsInfo?.selectable?.length
            ? modelsInfo.selectable
            : ALLOWED_MODELS) as readonly string[];
          return (
            <li key={agent} className="model-row">
              <span className="model-agent">{AGENT_LABELS[agent] ?? agent}</span>
              <div className="model-toggle" role="radiogroup" aria-label={`Model for ${agent}`}>
                {choices.map((m) => (
                  <button
                    key={m}
                    role="radio"
                    aria-checked={current === m}
                    className={`model-choice ${current === m ? "selected" : ""}`}
                    data-agent={agent}
                    data-model={m}
                    onClick={() => onChange(agent, m as AgentModel)}
                  >
                    {modelLabel(m)}
                  </button>
                ))}
              </div>
            </li>
          );
        })}
        <li className="model-row model-row-fixed">
          <span className="model-agent">
            Grounding evaluator
            <span className="model-agent-sub">independent check</span>
          </span>
          <span className="model-fixed-value" data-agent="evaluator">
            {modelsInfo?.evaluator_enabled && modelsInfo.evaluator_model
              ? modelLabel(modelsInfo.evaluator_model)
              : "not configured"}
          </span>
        </li>
      </ul>
      <p className="model-pane-note model-pane-foot">
        The evaluator is not selectable: it runs on a separate provider so that no model checks its
        own answer.
      </p>
    </aside>
  );
}
