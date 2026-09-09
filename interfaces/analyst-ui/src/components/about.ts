// Content for the "About ChennAI" overlay — a newcomer-facing, at-a-glance overview of what ChennAI is
// and does. Editorial (not a hover flowchart): a hero line, a four-step "how it works" strip, example
// questions, and trust principles. Documentation only; reads nothing from the backend. Grounded in the
// canonical description (root CLAUDE.md, "What it is"). All content is fictional
// "Bank of Madras" demo material.

export type Accent = "amber" | "blue" | "purple" | "neutral";

/** One-line hook + short "what it is" paragraph shown at the top of the overlay. */
export const ABOUT_HERO = {
  lead: "Ask counterparty credit risk in plain English.",
  body:
    "ChennAI is a conversational assistant for the counterparty credit risk teams at Bank of Madras. Ask a question " +
    "the way you'd ask a colleague — about exposures, limits, capital, or change history — and get a " +
    "clear, business-ready answer in the same chat. Every figure is pulled live from the bank's real " +
    "systems and carries its own provenance; nothing is guessed.",
};

export interface AboutStep {
  n: number;
  title: string;
  text: string;
  accent: Accent;
}

/** The "how it works" strip — the path a single question travels. */
export const ABOUT_STEPS: AboutStep[] = [
  {
    n: 1,
    title: "You ask",
    text: "Type a plain-English counterparty credit risk question — no query language, no system to log into.",
    accent: "amber",
  },
  {
    n: 2,
    title: "The orchestrator routes it",
    text: "A coordinator reads the question and hands it to the right specialist agents — splitting it up when it spans domains.",
    accent: "blue",
  },
  {
    n: 3,
    title: "Agents pull live data",
    text: "Each specialist fetches the numbers from the real source systems through governed, schema-checked tools.",
    accent: "purple",
  },
  {
    n: 4,
    title: "The work is checked",
    text: "Before you see it, ChennAI checks its own record of the run — was a tool really called, does every figure carry a source — and a separate model reviews whether the right data was asked for.",
    accent: "purple",
  },
  {
    n: 5,
    title: "You get a grounded answer",
    text: "The results are synthesized into one readable answer, with the source system, tool, and as-of date attached — and the checks are there to open.",
    accent: "amber",
  },
];

export interface AboutExample {
  text: string;
  accent: Accent;
}

/** Example questions spanning the six specialist domains (illustrative — mirrors the input placeholder). */
export const ABOUT_EXAMPLES: AboutExample[] = [
  { text: "What's the NSE utilization for a counterparty?", accent: "amber" },
  { text: "Which counterparties are in breach of their limits?", accent: "blue" },
  { text: "What drove the RWA movement this quarter?", accent: "purple" },
  { text: "Show the stress exposure under a severe scenario.", accent: "amber" },
  { text: "Summarize the latest release notes.", accent: "blue" },
  { text: "Any open risk issues in JIRA?", accent: "purple" },
];

export interface AboutPrinciple {
  title: string;
  text: string;
  accent: Accent;
}

/** "Why you can trust it" — the guarantees a newcomer most needs to know. */
export const ABOUT_PRINCIPLES: AboutPrinciple[] = [
  {
    title: "Tool-first",
    text: "Every live figure comes from a real system call. If the data isn't there, ChennAI says so — it never fills the gap from memory.",
    accent: "amber",
  },
  {
    title: "Provenance on every answer",
    text: "Source system, tool, as-of date, and data-quality state travel with each answer, so any number can be traced back.",
    accent: "blue",
  },
  {
    title: "Narrow specialists",
    text: "Six focused agents each own one domain — exposure, limits, capital & RWA, stress, change history, releases.",
    accent: "purple",
  },
  {
    title: "Independently checked",
    text: "Every answer carries a grounding audit: the exact calls made and the values passed to them, checked in code and reviewed by a separate model that did not write the answer. Click Provenance on any reply to see it.",
    accent: "amber",
  },
  {
    title: "Read-only",
    text: "ChennAI reports and explains. It makes no decisions, gives no advice, and changes nothing in any system.",
    accent: "neutral",
  },
];

/** Fictional-demo disclaimer + pointer to the deeper overlays, shown at the foot of the overlay. */
export const ABOUT_FOOTER =
  "ChennAI runs on invented data — \"Bank of Madras\", every counterparty, and all figures are invented " +
  "demo material, not real bank data or advice. Want to go deeper? Open Provenance on any answer for its grounding audit, or see System Architecture, Technical " +
  "Details, and Data Grounding.";
