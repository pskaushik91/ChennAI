import { useEffect } from "react";
import { ABOUT_HERO, ABOUT_STEPS, ABOUT_EXAMPLES, ABOUT_PRINCIPLES, ABOUT_FOOTER } from "./about";

/**
 * About ChennAI overlay: a newcomer-facing, at-a-glance overview of what ChennAI is and does — a hero
 * line, a four-step "how it works" strip, example questions, and trust principles. Uses the same modal
 * chrome (.arch-overlay / .arch-modal / .arch-head) as the other overlays, but an editorial layout
 * instead of the hover flowchart. Documentation only; reads nothing from the backend.
 */
export function AboutChennAI({ onClose, embedded }: { onClose?: () => void; embedded?: boolean }) {
  useEffect(() => {
    if (embedded) return; // when embedded in the About hub, the hub owns Escape/close.
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose?.();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, embedded]);

  const body = (
        // tabindex=0: this is the scrollable region and holds no focusable content of its own, so it
        // needs keyboard focus to be scrollable (axe scrollable-region-focusable).
        <div className="about-body" tabIndex={0}>
          {/* Hero */}
          <section className="about-hero">
            <p className="about-lead">{ABOUT_HERO.lead}</p>
            <p className="about-hero-body">{ABOUT_HERO.body}</p>
          </section>

          {/* Two-column region: "How it works" on the left, "What you can ask" + "Why you can
              trust it" stacked on the right — fills the wide hub modal. Collapses to one column
              on narrow widths (see .about-cols in styles.css). */}
          <div className="about-cols">
            <div className="about-col about-col-left">
              {/* How it works */}
              <section className="about-section" aria-labelledby="about-how-title">
                <h3 className="about-section-title" id="about-how-title">How it works</h3>
                <ol className="about-steps">
                  {ABOUT_STEPS.map((s, i) => (
                    <li className={`about-step accent-${s.accent}`} key={s.n}>
                      <span className="about-step-num" aria-hidden="true">{s.n}</span>
                      <span className="about-step-title">{s.title}</span>
                      <span className="about-step-text">{s.text}</span>
                      {i < ABOUT_STEPS.length - 1 && <span className="about-step-arrow" aria-hidden="true">→</span>}
                    </li>
                  ))}
                </ol>
              </section>
            </div>

            <div className="about-col about-col-right">
              {/* What you can ask */}
              <section className="about-section" aria-labelledby="about-ask-title">
                <h3 className="about-section-title" id="about-ask-title">What you can ask</h3>
                <ul className="about-examples">
                  {ABOUT_EXAMPLES.map((ex) => (
                    <li className={`about-example accent-${ex.accent}`} key={ex.text}>{ex.text}</li>
                  ))}
                </ul>
              </section>

              {/* Why you can trust it */}
              <section className="about-section" aria-labelledby="about-trust-title">
                <h3 className="about-section-title" id="about-trust-title">Why you can trust it</h3>
                <ul className="about-principles">
                  {ABOUT_PRINCIPLES.map((p) => (
                    <li className={`about-principle accent-${p.accent}`} key={p.title}>
                      <span className="about-principle-title">{p.title}</span>
                      <span className="about-principle-text">{p.text}</span>
                    </li>
                  ))}
                </ul>
              </section>
            </div>
          </div>

          <p className="about-footer">{ABOUT_FOOTER}</p>
        </div>
  );

  if (embedded) return body;

  return (
    <div className="arch-overlay" role="dialog" aria-modal="true" aria-label="About ChennAI"
         onClick={onClose}>
      <div className="arch-modal about-modal" onClick={(e) => e.stopPropagation()}>
        <header className="arch-head">
          <div>
            <h2 className="arch-title">About ChennAI</h2>
            <p className="arch-sub">
              A quick tour of what ChennAI is and how it answers your counterparty credit risk questions.
            </p>
          </div>
          <button className="arch-close" onClick={onClose} aria-label="Close about ChennAI">
            ×
          </button>
        </header>
        {body}
      </div>
    </div>
  );
}
