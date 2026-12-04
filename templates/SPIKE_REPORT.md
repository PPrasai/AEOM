---
artifact_id: ""            # e.g. "SPK-<project>-003"
artifact_type: spike_report
project: ""
version: 0.1.0
state: draft
risk_tier: low             # The spike itself is low-risk; its *conclusion* inherits the tier of the decision it feeds.
depends_on: []             # The artifact/question that commissioned the spike (e.g. FM axis, TOR, Discovery).
supersedes: null
owners: []
question: ""               # REQUIRED before any code is written. One sentence, answerable.
time_box: ""               # REQUIRED, e.g. "2 days". Harness halts the spike at expiry regardless of state.
code_location: ""          # Path/branch of disposable implementation. Deleted after freeze; never merged.
---

# Spike Report — <question, abbreviated>

> **MASTER MOLD — INSTRUCTIONS TO THE REASONING ENGINE**
> A Spike converts an `[A]`-tagged assumption into `[E1]` measured evidence. Rules:
> 1. **No question, no spike.** The front-matter `question` must be falsifiable and singular. "Explore X" is not a spike.
> 2. **Time-boxed.** When the box expires, report what was learned — an inconclusive result is still evidence about difficulty.
> 3. **Code is disposable, knowledge is permanent.** Spike code is never merged, never extended into production. Only this report survives.
> 4. §3 must contain raw measurements, not adjectives. "Fast enough" is an opinion; "p99 = 41 ms at 500 rps on <hardware>" is evidence.

## 1. Question & Success Criteria

- **Question (from front-matter):**
- **Decided in advance — result thresholds that mean YES / NO / INCONCLUSIVE:**

## 2. Method

Environment, dataset, load profile, versions — enough for a future project to judge whether this evidence transfers.

## 3. Results (raw, reproducible)

| Measurement | Value | Conditions |
|---|---|---|

## 4. Conclusion

- **Answer (YES / NO / INCONCLUSIVE):**
- **Confidence and validity limits (what this does NOT prove):**
- **Recommendation to the commissioning artifact:**

## 5. Knowledge Propagation (Harness completes)

| Field | Value |
|---|---|
| Evidence consumed by (artifact ID §) | |
| Spike code deletion | Recorded post-freeze as a `spike_code_deleted` ledger event (AIP-aeom-core-005) — never by editing this report. Run `check_transition.py --trigger spike_code_deleted` after deleting the code_location contents. |

## 6. Review Log

| Date | Reviewer domain | Verdict | Issues raised (IDs) |
|---|---|---|---|
