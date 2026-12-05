---
artifact_id: ""            # e.g. "AS-<project>-001"
artifact_type: architecture_spec
project: ""
version: 0.1.0
state: draft
risk_tier: high            # Architecture is always high-risk per governance_rules.json.
depends_on: []             # MUST reference the frozen Feasibility Matrix and Product Overview.
supersedes: null
owners: []
---

# Architecture Specification — <Project Name>

> **MASTER MOLD — INSTRUCTIONS TO THE REASONING ENGINE**
> 1. **Precondition:** the Feasibility Matrix this document depends on must be `frozen`. If it is not, stop and return control to the Harness.
> 2. Architecture *realizes* the frozen stack decision; it does not relitigate it. If writing this document surfaces evidence against the frozen stack, do not silently deviate — log a Discovery and raise a `change_requested` transition on the Feasibility Matrix.
> 3. Every structural decision (component boundary, sync vs. async, data ownership, consistency model) must state **at least one rejected alternative** inline, or reference a TRADE_OFF_RECORD for contested decisions. A decision with no alternative considered is an opinion, not engineering.
> 4. Every quality attribute claim in §5 must be **verifiable**: name the deterministic check (test, benchmark, scanner) that will prove it at the `implemented → verified` gate.
> 5. No section may be deleted. `N/A — <reason>` is challengeable in Architecture Review.

---

## 1. Context & Scope

- **System context diagram** (C4 level 1 — text/mermaid acceptable):
- **In scope / out of scope for this architecture version:**
- **Upstream frozen inputs:** (artifact IDs + versions)

## 2. Architectural Drivers

Restate, do not invent: the subset of Product Overview constraints and Feasibility Matrix flip-conditions that shape structure.

| Driver | Source (artifact ID §) | Architectural consequence |
|---|---|---|

## 3. Component Model (C4 level 2–3)

For each component:

| Component | Responsibility (one sentence) | Owns data? | Depends on | Rejected alternative & why |
|---|---|---|---|---|

**Dependency direction rules:** state the allowed dependency directions and what enforces them deterministically (lint rule, build check).

## 4. Data Architecture

- **Data ownership map** (which component owns which entity — exactly one owner each):
- **Consistency model per boundary** (strong / eventual, and why the weaker choice is acceptable where chosen):
- **Schema evolution & migration strategy:**
- **Retention, privacy, and residency handling** (trace to PO §6 constraints):

## 5. Quality Attribute Scenarios  ⚠ VERIFICATION CONTRACT

> Forcing function: each scenario names its deterministic verification. Scenarios without one cannot pass Architecture Review.
>
> **UI quality baseline (AIP-aeom-core-010).** If `project.json#ui` is set, add one row per Required item (`python aeom/scripts/check_baseline_coverage.py --project <dir> --list`) with its UQ id in the ID or Scenario column, or a row `UQ-nn N/A: <reason>`. UQ-06 (themes) may be N/A only on the owner's explicit decision. The approve and freeze transitions refuse a §5 that misses an item.

| ID | Attribute | Scenario (stimulus → response → measure) | Target | Verified by (deterministic check) |
|---|---|---|---|---|
| QA-01 | e.g. Latency | | | |

## 6. Cross-Cutting Concerns

- **Authentication & authorization model:**
- **Observability (logs, metrics, traces — what is mandatory per component):**
- **Failure handling & degradation strategy:**
- **Configuration & secrets management:**
- **UI quality baseline (UI projects):** the version applied (`project.json#ui.baseline`) and traits; the Offered items taken up (from PO §6); the items opted out, with reasons.

## 7. Contracts Plan

Enumerate the contracts this architecture commits to producing (each becomes its own artifact):

| Contract | Type (OpenAPI / schema / event / state machine) | Between | Risk tier |
|---|---|---|---|

## 8. Implementation Strategy Seed

- **Build order & rationale (which capability slices first, why):**
- **What must be spiked before implementation begins:** (link SPIKE_REPORT IDs)
- **Definition of Done for `implemented → verified` at architecture level:**

## 9. Architecture Decision Log

Small decisions inline; contested or cross-domain decisions get a TRADE_OFF_RECORD.

| ADR ID | Decision | Alternatives rejected | Evidence class | Trade-off Record? |
|---|---|---|---|---|

## 10. Assumptions & Open Questions  ⚠ FREEZE GATE

| ID | Assumption / Question | Blocking? | Resolution path | Owner | Status |
|---|---|---|---|---|---|

## 11. Review Log

| Date | Reviewer domain | Verdict | Issues raised (IDs) |
|---|---|---|---|
