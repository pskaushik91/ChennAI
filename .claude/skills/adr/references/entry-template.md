# P-series entry template

Append to `docs/architecture/decisions.md`, preceded by a `---` separator and a blank line.
Sections in **bold** are required; the rest are used when they apply. Drop a heading rather than
filling it with filler.

```markdown
---

## P<nn> — <one line, the decision itself, not the topic>

**Date:** YYYY-MM-DD

**Context:** Why this had to be decided now. The forcing condition — what broke, what was
contradictory, what a run surfaced, what a rule required. Name files, figures, and IDs. If a defect
prompted it, say how it was found and whether an existing test could have caught it.

**Decision:** What was chosen, stated so a reader can act on it. Use a bulleted list when the
decision has separable parts; each bullet should be independently checkable.

**Cause:** (defect entries only) The mechanism. Narrow and structural beats broad and vague — P53's
"`_execute_tool_call` handled the synthetic `resolve_counterparty` before the gateway path and
returned early without recording an invocation" is the standard.

**Consequences:** What this costs and what it forecloses. Include the verification actually run, by
target name, and the numbers where they matter. Never claim a check that did not execute.

**Not built (recorded, not claimed):** What was deliberately left undone, and why, precisely enough
that a later session can scope it as work rather than rediscover it as a gap.

**Superseded by / Supersedes:** (when applicable) The other IDs, with one line on what changed.
```

## Voice

- Past tense, specific, unhedged. "244 lines → 172 (−30%)", not "significantly shorter".
- Name the thing: `agents/_runtime/results.py`, `make eval-fast`, `GS_001_NYC`.
- Record what was rejected and why, so it is not re-litigated. Several entries exist mainly to stop a
  plausible-looking option from being tried again (P47, P50).
- Say what remains untrue or unverified. An entry that only reports success is less useful than one
  that marks its own edges.

## Never

- Renumber or rewrite `D1`–`D12`, or any existing `P` entry's ID.
- Put a secret, an API key, a model endpoint, or any `.env` value in an entry.
- Claim live-model acceptance without naming the model that actually ran.
