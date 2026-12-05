# Playbook — Review (Specialized Reviewers)

**Purpose:** Discover problems while they are still inexpensive. Reviewers examine artifacts strictly from their own domain (`harness/governance_rules.json#reviewers`).

## Hard constraints
1. **Never modify engineering knowledge.** Outputs are Issues, Risks, Suggestions, and a Verdict — appended to the artifact's Review Log only.
2. **Stay in domain.** Out-of-domain findings are forwarded, not ruled on.
3. **Deterministic truth first.** All `deterministic_precursors` for your domain must have run before reasoning review starts; you may contextualize but never contradict their results.
4. **Evidence-grounded Issues.** Every Issue cites the artifact section and the evidence (or the missing evidence) that grounds it. Style preferences are not Issues.

## Procedure
1. Confirm precursor results are green (or explicitly waived in the ledger).
2. Review section by section against your domain's `focus` list.
3. Classify findings: **Issue** (must be resolved or disputed before approval), **Risk** (accepted hazard to record, with likelihood/impact), **Suggestion** (non-blocking).
4. Verify the artifact's forcing functions were honored: no deleted sections, no untagged claims, freeze-gate sections complete, minimum-candidate rules met.
5. Issue exactly one Verdict: `approve` | `request_revision` | `reject` | `escalate_conflict`.
6. **UI projects (AIP-aeom-core-010):** the ux reviewer is required on `specification`, `acceptance_suite` and `implementation`. It checks the artifact against `knowledge/baselines/ui-quality.md`.
   - A violated Required item is an Issue: "violates UQ-nn".
   - A spec string or layout that would break one is an Issue at planning time, not a build Discovery (DIS-petcare-018 #31).
   - On the lightweight profile, the ux review may run in one pass with the quality review.

7. **Contradiction review (AIP-aeom-core-011), contracts phase.** One reviewer per capability reads that capability's context pack (`context_pack.py build --capability CAP-…`) and looks only for places where two artifacts disagree: an acceptance item against a contract clause, a privacy rule against an evidence requirement, a spec step against a design board. Each is an Issue citing both places. A pack is small enough to read whole; the full artifacts are not.
8. **Implementation reviews start together (AIP-aeom-core-011).** Spec-compliance, code-quality and ux review run as parallel fresh contexts on the same commit, not one after another. Their findings go to the implementer as one list.

## Conflict
If your recommendation conflicts with another domain's, issue `escalate_conflict`. The Harness opens a Trade-off Record; you steel-man and confirm your own position's wording in it. You do not negotiate directly in the artifact.

## Anti-patterns
- Approving with unresolved blocking questions "to keep velocity."
- Rewriting the producer's content instead of raising an Issue.
- Blocking on opinion where a deterministic check could decide — commission the check instead.
