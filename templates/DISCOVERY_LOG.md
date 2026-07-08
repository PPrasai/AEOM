---
artifact_id: ""            # e.g. "DIS-<project>-014" — one record per discovery
artifact_type: discovery
project: ""
version: 0.1.0
state: draft
risk_tier: ""              # Set by triage: tier of the artifact the discovery impacts.
depends_on: []             # Artifact(s) the discovery invalidates or extends.
supersedes: null
owners: []
discovered_during: ""      # capability + task, e.g. "implement:CAP-003"
implementation_paused: false   # true ⇒ Harness has halted the affected implementation loop
---

# Discovery — <short title>

> **MASTER MOLD — INSTRUCTIONS TO THE REASONING ENGINE**
> A Discovery is logged the moment implementation or planning encounters knowledge that upstream artifacts lack. Rules:
> 1. **Never patch silently.** Working around a missing requirement in code without logging it is the primary failure mode AEOM exists to prevent.
> 2. If the affected upstream artifact is `frozen`+, this Discovery is the evidence attached to its `change_requested` transition.
> 3. Distinguish fact from proposal: §2 is what was *observed* (evidence-tagged), §4 is what you *suggest* — governance decides.

## 1. What Was Being Attempted

## 2. What Was Discovered (observed facts only, evidence-tagged)

## 3. Impacted Knowledge

| Artifact ID | Section | Nature of impact (missing / wrong / incomplete) | Blocking? |
|---|---|---|---|

## 4. Proposed Knowledge Update

## 5. Governance Triage (Harness/authority completes)

| Field | Value |
|---|---|
| Risk tier assigned | |
| Action (update artifact / spike / accept & document / reject) | |
| change_requested raised on | |
| Implementation resume condition | |

## 6. Review Log

| Date | Reviewer domain | Verdict | Issues raised (IDs) |
|---|---|---|---|
