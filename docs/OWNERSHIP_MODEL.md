# Ownership Model

Commit count is a bad proxy for understanding: it overweights ancient mass-refactors and
drive-by formatting. Code Atlas scores ownership per **(file, contributor)** as a weighted
blend of four normalized components:

```
ownership(f, c) = 0.35 · R(f, c)   recency-weighted modification frequency
               + 0.25 · P(f, c)   proportion of line changes
               + 0.20 · Q(f, c)   pull-request involvement
               + 0.20 · V(f, c)   review participation
```

All components are shares in [0, 1] that sum to 1 across contributors of a file, so the
final scores are also shares of total knowledge of that file.

## Components

**R — recency-weighted modification frequency.** Each commit by `c` touching `f`
contributes `exp(-ln2 · age_days / 90)` — a 90-day half-life. A commit today counts 1.0,
a commit a year ago ≈ 0.06. This captures *current* familiarity: frequent recent editors
dominate. Normalized over all contributors of `f`.

**P — proportion of edits.** `c`'s share of total line changes (additions + deletions)
on `f` across all history. This captures *depth*: the person who wrote 80% of the file
retains structural knowledge even if inactive lately. Deliberately not decayed — it
balances R's recency bias.

**Q — pull-request involvement.** Share of merged PRs touching `f` that `c` authored.
PR authorship signals owning a *change end-to-end* (design, tests, review response),
a stronger signal than a raw commit.

**V — review participation.** Share of reviews submitted on PRs touching `f`. Reviewers
read and judge code they didn't write — frequently the only people besides the author who
understand it.

## Renormalization

If a component has no data for a file (e.g. no PRs ingested because no GitHub token, or a
file never reviewed), its weight is redistributed proportionally over the components that
do have data. A repo ingested purely from git history still gets well-defined ownership
from R and P.

## Derived knowledge metrics (per file, aggregated to modules)

- **Concentration (HHI)** — `Σ share²` over contributors. 1.0 = single owner;
  near 1/n = evenly spread. The standard Herfindahl–Hirschman index.
- **Bus factor** — smallest k such that the top-k owners hold ≥ 50% of ownership.
  Bus factor 1 on actively-churning code is flagged as a knowledge risk.
- **AI share** — recency-weighted fraction of line changes from commits classified as
  AI-authored/assisted (bot identities, AI `Co-authored-by` trailers, generator markers).
- **Churn** — line changes in the trailing 30/90 days.

## PR risk score (0–100)

Weighted blend, each factor normalized to [0,1], reported with its breakdown so the score
is explainable in the UI:

| Factor | Weight | Rationale |
|---|---|---|
| Size (log-scaled lines changed) | 20 | big diffs hide bugs |
| Breadth (files touched) | 10 | cross-cutting changes are riskier |
| Knowledge concentration of touched files | 20 | single-owner code has no second reader |
| Bus-factor-1 hotspots touched | 15 | worst-case concentration, explicitly |
| Author unfamiliarity (1 − author's ownership of touched files) | 20 | editing code you don't own |
| AI share of touched files | 15 | heavily AI-maintained code gets extra scrutiny |

## Reviewer recommendation

For a set of changed files, candidates are scored by
`Σ_files ownership(f, c) · weight(f)` (weight = lines changed in the PR), excluding the
author, with a small boost for recent review activity in those files. The top owners of
exactly the code being changed — the people most likely to catch a real problem — are
returned with per-file reasons.
