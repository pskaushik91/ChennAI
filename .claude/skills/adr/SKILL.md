---
name: adr
description: Record a material ChennAI implementation decision in docs/architecture/decisions.md using the P-series format, add its companion entry to docs/implementation-status.md, and re-check every citation of the IDs it touches. Use when a decision has been made that root CLAUDE.md §5.2 requires to be written down, or when an existing P-entry needs superseding.
---

# Record a decision (P-series)

Root `CLAUDE.md` §5.2 requires material decisions to be recorded and §7 requires that changing one is
followed by grepping for its ID and updating everything that cites it. This skill does both, in the
house format, so entry 56 reads like entry 1.

`docs/architecture/decisions.md` is the authoritative log; `docs/implementation-status.md` carries a
short companion entry. Both are updated together — a decision in one and not the other is the failure
mode this skill exists to prevent.

Both files open with a **generated `## Index` block** built by parsing their own `## ` headings
(root `CLAUDE.md` §9). So the order is fixed: **append the entry first, then run `make gen`** —
running `make gen` first silently omits the new ID, and skipping it leaves the index stale, which
fails `make gen-check` and the contract suite.

## What counts

Record it if it constrains future work: a contract or schema change, a tool-scope change, a routing
or grounding behaviour change, a dependency or tooling change, a rejected option worth not
re-litigating, a deviation from a hard rule in root §3.

Do **not** record ordinary engineering: naming, formatting, a library choice already inside the
sanctioned stack, routine debugging, a test fix. Root §5.3 is explicit that those proceed without
ceremony.

## Procedure

**1. Find the next number.** The series is contiguous and never reuses an ID:

```
grep -oE '^## P[0-9]+' docs/architecture/decisions.md | sort -t P -k2 -n | tail -3
```

Take the highest and add one. If the decision *supersedes* an existing entry, still allocate a new
number and mark the old one — the log is append-only. `D1`–`D12` are the frozen upstream
reconciliations; never renumber or rewrite them.

**2. Write the entry.** Append to `docs/architecture/decisions.md`, preceded by a `---` separator
line and a blank line, following `references/entry-template.md` in this skill directory. Match the
prevailing voice: past tense, specific, naming files and figures.

The heading `## P<nn> — <title>` **is the index source**: that one line is all a future session sees
before deciding whether to open the entry, so the title must stand alone as a summary, and lineage
belongs in it (`(supersedes P9)`, `(superseded by P26)`) — that is how the index shows it.

Two conventions carry real weight:

- **`**Context:**` explains why the decision was forced**, not what was done. An entry whose context
  could describe any decision is not worth having written.
- **`**Not built (recorded, not claimed):**`** is where an entry earns its keep. State what was
  deliberately left undone and why, so a later session does not mistake absence for oversight. P52's
  note that "ruff, mypy, black and flake8 are all absent … making it enforceable is its own piece of
  work" is the model: it named the gap precisely enough that closing it later became a scoped task.

Never claim a verification that has not run. If the entry says `make gate` passed, it passed, and the
entry names the model that was actually used.

**3. Add the status entry.** Append to `docs/implementation-status.md` in the established shape:

```
## Post-Phase-N — <short title> (P<nn>)

<one paragraph: what changed, where, and what was verified. Ends "Details in **P<nn>**.">

### External blockers
- None.
```

Then update the **hand-written `## Current state` block** at the top of that file — at minimum its
`Latest recorded decision` line. It sits *outside* the generated index, so nothing regenerates it and
nothing fails if you forget: it just quietly starts naming the wrong decision, which is the drift
root `CLAUDE.md` §9.3 exists to prevent.

**4. Re-check citations.** For every ID the decision touches — the new one and any it supersedes:

```
grep -rn "P<nn>\b" --include="*.md" --include="*.py" --include="*.ts" --include="*.tsx" . \
  | grep -v node_modules | grep -v '\.venv'
```

The eleven `CLAUDE.md` files, `README.md`, and Python docstrings all cite P-numbers. A superseding
decision means every citation of the old ID needs to still be true, or needs updating. Report what
you changed.

**5. Verify.** `make gen` is **always** required — the two `## Index` blocks are generated from the
entries you just appended, so every P-entry makes them stale. Then `make gen-check` to confirm.
If the decision changed code as well as documentation, also run what it claims: `make lint`,
`make eval-fast`, and `make test` at minimum. A tool-registry, tool-scope, or service-route change
regenerates the tool catalogue in the same `make gen` pass.

## Before finishing

Re-read the entry as someone who was not in the conversation. If the context does not explain why the
decision was forced, or the consequences do not say what it costs, it is not finished. A decision log
whose entries only say what changed is a changelog, and git already is one.
