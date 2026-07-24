import { useEffect, useRef } from "react";
import type { AgentModel, AgentModels } from "../types";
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

const MODEL_LABELS: Record<AgentModel, string> = {
  "gpt-5.4-nano": "GPT 5.4 nano",
  "gpt-5.4-mini": "GPT 5.4 mini",
};

/**
 * Per-agent model selection pane (P29): lists the orchestrator + 6 specialists with the
 * model each runs on. The selection is request-scoped (sent as `agent_models`), held only
 * for the session, and reset by New chat.
 */
export function ModelPane({
  models,
  onChange,
  onClose,
}: {
  models: AgentModels;
  onChange: (agent: string, model: AgentModel) => void;
  onClose: () => void;
}) {
  const paneRef = useRef<HTMLDivElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);

  // Focus management (WS4): move focus into the pane on open; Esc closes; a simple focus trap
  // keeps Tab within the dialog. Focus returns to the trigger via onClose in the parent.
  useEffect(() => {
    closeRef.current?.focus();
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") {
        e.stopPropagation();
        onClose();
        return;
      }
      if (e.key !== "Tab" || !paneRef.current) return;
      const focusable = paneRef.current.querySelectorAll<HTMLElement>(
        'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])',
      );
      if (focusable.length === 0) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    }
    document.addEventListener("keydown", onKey, true);
    return () => document.removeEventListener("keydown", onKey, true);
  }, [onClose]);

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
          return (
            <li key={agent} className="model-row">
              <span className="model-agent">{AGENT_LABELS[agent] ?? agent}</span>
              <div className="model-toggle" role="radiogroup" aria-label={`Model for ${agent}`}>
                {ALLOWED_MODELS.map((m) => (
                  <button
                    key={m}
                    role="radio"
                    aria-checked={current === m}
                    className={`model-choice ${current === m ? "selected" : ""}`}
                    data-agent={agent}
                    data-model={m}
                    onClick={() => onChange(agent, m)}
                  >
                    {MODEL_LABELS[m]}
                  </button>
                ))}
              </div>
            </li>
          );
        })}
      </ul>
    </aside>
  );
}
