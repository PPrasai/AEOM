---
artifact_id: ""            # e.g. "FM-<project>-001"
artifact_type: feasibility_matrix
project: ""
version: 0.1.0
state: draft
risk_tier: high            # Stack selection is architecture-defining. Always high.
depends_on: []             # MUST reference the Product Overview (or Vision) artifact ID.
supersedes: null
owners: []
evaluation_mode: full      # "full" (product + technical) or "technical_only" (detailed-overview route)
---

# Feasibility Matrix — <Project Name>

> **MASTER MOLD — INSTRUCTIONS TO THE REASONING ENGINE**
> This organization has **no default stack**. Your job is to derive the optimal stack from the constraints in Product Overview §6 — never from popularity, familiarity bias, or training-data priors. Rules:
> 1. **Constraints first.** §1 must be completed and traced to the Product Overview before any option is listed. An evaluation criterion that doesn't map to a constraint is a defect.
> 2. **Minimum 3 candidates per decision axis** (language, framework, infrastructure). If you cannot name 3 credible candidates, log a Discovery — you are missing knowledge, not options.
> 3. **Evidence Before Opinion.** Every score must carry an evidence class tag (`[E1]`–`[E4]`, `[A]` — see PRODUCT_OVERVIEW.md). Scores backed only by `[A]` cannot decide an axis: the Harness must route that axis to a **Spike** before this artifact can be approved.
> 4. **Show rejected options.** The losing candidates and *why they lost* are permanent institutional knowledge.
> 5. **No composite hand-waving.** Weighted scores are decision *support*; §6 must argue the recommendation in prose against the top alternative, and name the conditions under which the recommendation would flip.

---

## 1. Decision Drivers (traced from Product Overview §6)

| Driver ID | Constraint (verbatim from PO §6) | Weight (1–5) | Rationale for weight |
|---|---|---|---|
| D-01 | | | |

## 2. Language Evaluation

### Candidates

| Candidate | Why it is a credible candidate (evidence) |
|---|---|

### Scoring (1–5 per driver; every cell tagged with evidence class)

| Driver | Weight | Candidate A | Candidate B | Candidate C |
|---|---|---|---|---|

### Trade-off narrative

For each candidate: strongest argument *for*, strongest argument *against*, and what evidence would change the assessment. ≥ 1 paragraph each.

## 3. Framework Evaluation

*(Same structure as §2: candidates → scored matrix → trade-off narrative. Frameworks are evaluated **conditional on** the leading language candidates; state the conditioning explicitly.)*

## 4. Infrastructure Evaluation

*(Same structure as §2. Must cover at minimum: compute model (serverless / containers / VMs), data store(s), messaging/eventing if applicable, hosting/cloud posture, and operational burden vs. team skills driver.)*

## 5. Cross-Cutting Risks & Unknowns

| ID | Unknown | Affected axis | Cheapest resolution (Spike / Discovery / accept risk) | Est. cost of being wrong |
|---|---|---|---|---|

## 6. Recommendation  ⚠ FREEZE GATE

> Cannot be completed while any axis is decided solely on `[A]`-tagged scores.

- **Recommended stack (language / framework / infrastructure):**
- **Runner-up stack and the argument that defeated it:**
- **Flip conditions** — observable facts that, if discovered, invalidate this recommendation:
- **Spikes required before Architecture freeze:** (IDs, linked to SPIKE_REPORT artifacts)

## 7. Q&A Resolution Log (Brainstorming capability)

Populated during the Brainstorm Q&A loop for the vision-document route. Each entry must trace to a Product Overview §9 question.

| Question ID | Question | Answer / Decision | Decided by | Evidence |
|---|---|---|---|---|

## 8. Review Log

| Date | Reviewer domain | Verdict | Issues raised (IDs) |
|---|---|---|---|
