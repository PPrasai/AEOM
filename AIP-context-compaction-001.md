---
artifact_id: AIP-aeom-core-001
artifact_type: aeom_improvement_proposal
project: aeom-core
version: 0.1.0
state: draft
risk_tier: high
depends_on: []
supersedes: null
owners: ["Parikshit"]
open_questions_remaining: 2
---

# AEOM Improvement Proposal — Context Compaction & Save-State Protocol

> **STATUS: DRAFT — NOT APPLIED.** Per `README.md#evolving-this-workspace`, any change to `aeom/` is a high-risk AEOM Improvement Proposal and follows the full artifact lifecycle. This document proposes edits to `AEOM.md`, `harness/`, and `scripts/`; it does **not** enact them. Nothing is frozen, and `AEOM.md`, `ledger.json`, and the schemas are untouched. Acceptance belongs to the named owner.

## 1. Problem

Long sessions degrade in two ways the current model does not explicitly address: (a) reasoning quality decays as context fills with exploratory chatter, and (b) carrying that context forward inflates token cost. AEOM already asserts that "the ledger, not conversation memory, is the source of truth" [E1: `CLAUDE.md`], but it defines **no protocol for deliberately shedding conversation context** while guaranteeing that nothing durable is lost in the process. Today, a context wipe (planned or accidental) mid-work can strand facts that were proven but not yet written to a governed artifact.

## 2. Goal

Prevent context degradation and reduce token cost by compacting sessions on **deterministic boundaries**, while guaranteeing durable state survives every compaction. The design must not require the reasoning engine to estimate its own token count, which it cannot do reliably [A].

## 3. Relationship to the original request

This proposal preserves the intent of the four submitted directives but redirects three of them onto AEOM-native mechanisms, because as literally specified they collide with existing hard rules:

- **"AI monitors ~150k tokens and self-triggers"** → reassigned to the **Harness** (Pillar 2 is explicit that the Harness "is not an AI model"). The token threshold is retained only as a *fallback* signal, entered as an assumption `[A]` pending validation, not as a frozen fact.
- **"Append a `### Pre-Compaction State` markdown block to the ledger"** → **rejected as written.** `ledger.json` is machine-owned and schema-governed; `CLAUDE.md` forbids hand-editing it, and appending prose to JSON is malformed. The save-state instead lives in a governed `CHECKPOINT.md` artifact that the ledger *references* via tooling.
- **"Required ledger details" (ground truths / lock-ins / blockers / next step)** → retained in full, but expressed as **pointers into existing homes** wherever those homes exist (evidence IDs, frozen contract IDs, Discovery IDs, routing node), with verbatim snapshots only for facts not yet promoted to an artifact.
- **"Write ledger to disk, confirm, then wipe"** → retained and strengthened into the deterministic sequence in §4.3.

## 4. Proposed protocol

### 4.1 Three compaction triggers (deterministic first, heuristic last)

**Tier A — Milestone checkpoint (primary).** At every artifact **freeze**. This boundary is already instrumented — `CLAUDE.md` mandates `report_metrics.py --save` after each milestone and `build_knowledge_index.py` after any freeze [E1]. A checkpoint write is appended to that existing ritual, then the session may compact. This is the default and covers the common case with zero new judgement calls.

**Tier B — Phase-boundary compaction (mandatory, largest token win).** At the knowledge→implementation "implementation-ready" stop, and at any project handoff. This is already a hard stop where the human takes over on a cheaper model [E1: `CLAUDE.md#phase-separation`]; it is the single best point to shed the entire knowledge-phase reasoning trail, because all decisions are frozen and fully pointer-able.

**Tier C — Emergency checkpoint (fallback, in-session).** Fired *between* milestones by a **deterministic budget signal the Harness can actually observe** — accumulated conversation bytes/token estimate against the `context_management.json` default (seeded 150k), OR turn-count since last checkpoint exceeding a configured max. "Performance decay" is explicitly *not* a trigger, because it is unobservable to tooling. Because artifacts may not yet exist here, this checkpoint leans on verbatim snapshots and carries a mandatory **promote-on-resume** obligation (§4.4). [addresses Q-review issue Q2]

Rationale for milestone-primary over the original threshold-only design: milestones are observable events, so no self-token-counting is needed; and compaction at a freeze is *safest* because durable knowledge is already on disk in governed form. Milestone-only is insufficient alone — a single implementation/spike-heavy milestone can exhaust context before its freeze — which is exactly why Tier C exists [A].

### 4.2 The checkpoint artifact

A rolling `<project>/.aeom/CHECKPOINT.md` per project (or a `.aeom/checkpoints/` dir), carrying valid front-matter and written **only** by tooling (proposed `scripts/checkpoint.py`), never by hand. Checkpoints are **project-local and never written into the global `aeom/` methodology repo** — same rule as the project ledger and artifacts.

Checkpoints are **ephemeral resume state, not engineering knowledge, so they are `.gitignore`d and not tracked at all** (owner decision). This fully resolves security S2 (no version-control history to expose) and removes any need for a ledger reference or schema change — a resuming session reads the fixed `.aeom/CHECKPOINT.md` path by convention. `ledger.json` and artifacts remain tracked as normal.

Two integrity rules close the remaining review findings:

- **No cross-tier clobber (addresses A1):** a lower-information Tier C emergency checkpoint may not overwrite a richer Tier A/B milestone checkpoint. `checkpoint.py` keeps the last *N* checkpoints (config, default 3) and never discards a milestone checkpoint in favor of an emergency one.
- **Pointer validity on resume (addresses A2):** every artifact/evidence ID referenced by a checkpoint is re-validated on resume; a pointer to a `superseded`/`rejected`/missing artifact is a dangling reference and is surfaced, not silently trusted.

### 4.3 Checkpoint contents (pointers first, snapshots only when forced)

| Original directive | AEOM-native representation |
|---|---|
| Verified Ground Truths | Evidence IDs `[E1]`–`[E4]` of the artifacts/tests that prove them. Verbatim snapshot **only** if the fact is proven but not yet in any artifact. |
| Architectural Lock-ins | IDs of the relevant **frozen** contracts / architecture specs. |
| Active Blockers | The open `DIS-*` Discovery Log ID(s); a new Discovery is opened if none exists. |
| Immediate Next Step | The current routing node from `workflow_routing.json`, plus one concrete directive. |

**Secret handling (addresses security S1 — non-blocking):** verbatim snapshots may contain endpoints with embedded tokens, credentials, or PII. Because checkpoints are git-ignored and local-only, this is best-effort: `checkpoint.py` runs a redaction pass over snapshots and references secrets by name/location rather than value, but a hit does not hard-block the write.

### 4.4 Execution sequence (disk before wipe)

1. Harness assembles the checkpoint from the sources above.
2. **Best-effort redaction** over snapshots (non-blocking; git-ignored local file) — secrets by name/location, not value.
3. Tooling writes `CHECKPOINT.md`.
4. `lint_frontmatter.py CHECKPOINT.md` must pass.
5. Verify the file exists on disk.
6. **Only then** execute conversation summary + context compaction.
7. On resume: pointers are re-validated (A2); any verbatim-snapshotted ground truth from a Tier C checkpoint **must** be promoted to a proper evidence-tagged artifact. `checkpoint.py` marks each snapshot `promoted: false` on write and a resume check flags any that remain unpromoted — a deterministic guard, not a memory-dependent habit (addresses Q1). Unpromoted facts are treated as `[A]` and re-validated. Snapshots are not allowed to become a shadow source of truth.

### 4.5 Where the change lands

- `AEOM.md`: one short principle only (methodology stays conceptual) — *"Session context is disposable; durable state is not. The Harness checkpoints to disk before any context loss and prefers references over transcribed facts."*
- `harness/context_management.json` (new): the trigger tiers and the 150k starting default — **operational config, tuned from degradation telemetry, not frozen engineering knowledge.** This keeps the freeze free of any `[A]`-class claim.
- `scripts/checkpoint.py` (new): the deterministic writer + the §4.3 sequence.
- `<project>/.gitignore`: add `.aeom/CHECKPOINT.md` (or `.aeom/checkpoints/`). **No `state_ledger.schema.json` change** — compactions are untracked, so the ledger is untouched.

## 5. Risks / open questions

1. **Threshold — resolved by demotion.** 150k is no longer frozen knowledge; it is an operational config default in `context_management.json`, seeded and tuned from telemetry. Nothing `[A]` reaches the freeze gate. (Optional later: a Spike to calibrate the default from measured degradation-vs-context data.)
2. **Rolling vs. archived checkpoints.** Rolling minimizes clutter but relies on git for history; some projects may want retained checkpoints. Owner call.
3. **Milestone granularity.** "Milestone = every freeze" (frequent, fine-grained) vs. "milestone = phase completion" (rarer, cheaper). Proposal assumes freeze-level for Tier A + phase-level for Tier B; confirm.

## 6. Recommended path to acceptance

`review` (see Appendix A) → `revise` (remediations for the request_revision verdict, already folded into this draft) → **owner approval + architecture-reviewer approval** (high-tier `approved_to_frozen` = `named_human_owner_plus_architecture_reviewer`; no reasoning engine may grant it) → `frozen`. Only then apply the §4.5 edits and re-run `build_knowledge_index.py`. Note: registering this AEOM-level AIP under a ledger is itself blocked today — see AIP-aeom-core-002.

---

## Appendix A — Specialized Review Log

> Reviews performed by the Review capability per `governance_rules.json#reviewers`. Deterministic precursors (front-matter lint) pass. Each Issue cites a section and the evidence or missing evidence that grounds it. Verdicts: approve | request_revision | reject | escalate_conflict. **No reasoning engine may grant a high-tier approval**, so the highest verdict available here is `request_revision`; `approve`/`freeze` authority is the named human owner plus architecture reviewer.

### A.1 Architecture review — Verdict: request_revision
- **Issue ARCH-1 (§4.2):** Rolling single checkpoint coupled "latest" with "best"; a thin Tier C checkpoint could overwrite a rich milestone one, losing resume state. *Missing evidence: no invariant protecting milestone checkpoints.* → **Resolved** (no-cross-tier-clobber + last-N).
- **Issue ARCH-2 (§4.2/§5):** Checkpoint pointers to artifact IDs can dangle if the target is later superseded/rejected; no integrity rule on resume. → **Resolved** (pointer re-validation on resume).
- **Suggestion ARCH-3 (§4.1):** Reusing the existing `report_metrics`/`build_knowledge_index` milestone hook rather than a parallel trigger path is the right call for maintainability — retained as a design strength.

### A.2 Security review — Verdict: request_revision (blocking)
- **Issue SEC-1 (§4.3):** Verbatim "ground truth" snapshots (endpoints, payloads) can capture tokens/credentials/PII written to disk. → **Resolved (downgraded to non-blocking):** checkpoints are git-ignored and local-only, so best-effort redaction + reference-by-name suffices; no hard gate needed.
- **Issue SEC-2 (§4.2):** Checkpoints in git history are a durable exposure. → **Resolved (owner decision):** compactions are `.gitignore`d and never tracked — there is no history to expose.

### A.3 Quality review — Verdict: request_revision
- **Issue QUAL-1 (§4.4 step 8):** Promote-on-resume was a manual, skippable habit → regression risk of silent `[A]` degradation. Needs an executable check. → **Resolved** (`promoted: false` flag + deterministic resume guard).
- **Issue QUAL-2 (§4.1 Tier C):** "Context degradation / performance decay" is not tooling-observable; trigger under-specified. → **Resolved** (concrete byte/turn budget signal).
- **Risk QUAL-3 (§4.2):** `checkpoint.py` needs a round-trip test (write → compact → resume reconstructs working state) before the subsystem could ever reach `verified`. *Carried as an implementation-phase verification requirement.*

### A.4 Cross-domain note — potential Trade-off Record
Security's "keep checkpoints out of VCS" and Architecture's "retain history for rollback" mildly conflicted (§4.2). **Resolved by owner decision:** last-N checkpoints retained locally under git-ignored `.aeom/`, never tracked — satisfying both without a Trade-off Record.

### A.5 Consolidated verdict: **request_revision → remediated in this draft.**
All blocking issues are addressed in the body above. Remaining gate: high-tier `approved → frozen` signoff by the named human owner **and** an architecture reviewer. QUAL-3 is deferred to implementation-phase verification.
