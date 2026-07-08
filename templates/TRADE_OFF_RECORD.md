---
artifact_id: ""            # e.g. "TOR-<project>-001"
artifact_type: trade_off_record
project: ""
version: 0.1.0
state: draft
risk_tier: ""              # Inherits the risk tier of the artifact in conflict. Set on creation.
depends_on: []             # The artifact(s) whose review produced the conflict.
supersedes: null
owners: []
conflict_between: []       # Reviewer domains in conflict, e.g. ["security", "performance"]
resolution_authority: ""   # Filled by Harness from governance_rules.json based on risk tier.
---

# Trade-off Record — <short title>

> **MASTER MOLD — INSTRUCTIONS TO THE REASONING ENGINE**
> A Trade-off Record is created by the Harness when specialized reviewers issue **conflicting recommendations**, or when a Produce step must choose between options with material downsides either way. Rules:
> 1. **Steel-man both sides.** Each position must be written so its own reviewer would endorse the wording. A weak version of either side invalidates the record.
> 2. **Evidence Before Opinion.** Positions argue from tagged evidence (`[E1]`–`[E4]`, `[A]`). If both sides rest on `[A]`, the mandated resolution is a Spike, not a judgement call — say so in §5.
> 3. The reasoning engine may **propose** a resolution (§5) but never **accept** it. Acceptance belongs to the resolution authority named in front-matter, per `harness/governance_rules.json`.
> 4. Accepted trade-offs are permanent institutional knowledge: they are frozen, indexed, and cited by future projects. Write for a reader two years from now.

---

## 1. The Conflict

- **Decision under contention (one sentence):**
- **Artifact & section where it surfaced:** (artifact ID §)
- **Why this cannot be resolved by deterministic tooling:**

## 2. Position A — <domain>

- **Recommendation:**
- **Rationale (evidence-tagged):**
- **Risks if overruled:**
- **What evidence would change this position:**

## 3. Position B — <domain>

*(identical structure to §2)*

## 4. Options Analysis

| Option | Satisfies A? | Satisfies B? | Cost / complexity | Reversibility | Evidence basis |
|---|---|---|---|---|---|
| A's recommendation | | | | | |
| B's recommendation | | | | | |
| Hybrid / third option | | | | | |

> Forcing function: a third option must be genuinely explored. Most reviewer conflicts are resolved by reframing, not by picking a winner.

## 5. Proposed Resolution

- **Proposal:**
- **Why the losing concern is acceptable (or how it is mitigated):**
- **Follow-up obligations created** (monitoring, revisit triggers, spikes):
- **Revisit condition** — the observable fact that reopens this trade-off:

## 6. Decision  ⚠ COMPLETED ONLY BY RESOLUTION AUTHORITY

| Field | Value |
|---|---|
| Accepted option | |
| Decided by | |
| Date | |
| Dissent noted | |

## 7. Review Log

| Date | Reviewer domain | Verdict | Issues raised (IDs) |
|---|---|---|---|
