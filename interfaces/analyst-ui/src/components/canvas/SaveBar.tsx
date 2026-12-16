/** The inspector's foot while an agent has unsaved edits: what is wrong, Discard, and Save. */
export function SaveBar({
  problems,
  busy,
  onSave,
  onDiscard,
}: {
  problems: string[];
  busy: boolean;
  onSave: () => void;
  onDiscard: () => void;
}) {
  return (
    <div className="canvas-savebar" role="region" aria-label="Unsaved changes">
      <div className="canvas-savebar-text">
        <span className="canvas-savebar-title">Unsaved changes</span>
        {problems.map((p) => (
          <span key={p} className="canvas-savebar-problem">{p}</span>
        ))}
      </div>
      <button type="button" className="canvas-secondary" onClick={onDiscard} disabled={busy}>
        Discard
      </button>
      <button type="button" className="canvas-primary" onClick={onSave}
              disabled={busy || problems.length > 0}>
        Save for everyone
      </button>
    </div>
  );
}
