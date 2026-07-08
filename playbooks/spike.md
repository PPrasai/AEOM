# Playbook — Spike

**Purpose:** Answer an engineering question by experiment when reasoning cannot. A spike converts an `[A]` assumption into `[E1]` measured evidence. Code is disposable; knowledge is permanent.

## Commissioning (Harness refuses to start otherwise)
1. A **falsifiable, singular question** in SPIKE_REPORT front-matter ("Can library X sustain 500 rps at p99 < 50 ms on our target hardware?"). "Explore X" is rejected.
2. A **time box**. Extending once = medium-tier approval; twice = high-tier (`governance_rules.json#spike_governance`).
3. Success/failure thresholds written **before** any code (SPIKE_REPORT §1) — deciding thresholds after seeing results is evidence laundering.

## Execution
- Build the cheapest artifact that can answer the question. Ignore production concerns (error handling, style, coverage) except where they affect the measurement's validity.
- Record environment, versions, dataset, and load profile (§2) so future projects can judge evidence transfer.
- Capture raw measurements, not adjectives (§3).

## Conclusion & disposal
1. Answer YES / NO / INCONCLUSIVE against the pre-declared thresholds. Time-box expiry with no answer → INCONCLUSIVE, plus what was learned about difficulty.
2. State validity limits: what the result does *not* prove.
3. Feed the conclusion to the commissioning artifact (Feasibility Matrix axis, Trade-off Record, Discovery).
4. **Delete the spike code** after the report freezes. Merging spike code into implementation is a high-tier governance violation.

## Anti-patterns
- Spikes that quietly grow into the first production implementation.
- Benchmarking on hardware/data unrepresentative of the constraint being tested, then generalizing.
- Running a spike to confirm a decision already made.
