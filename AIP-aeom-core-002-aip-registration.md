---
artifact_id: AIP-aeom-core-002
artifact_type: aeom_improvement_proposal
project: aeom-core
version: 0.1.0
state: draft
risk_tier: high
depends_on: []
supersedes: null
owners: ["Parikshit"]
open_questions_remaining: 1
---

# AEOM Improvement Proposal — Governed Registration Path for AEOM-Level Proposals

> **STATUS: DRAFT — NOT APPLIED.** High-tier AIP; freeze authority is the named human owner plus an architecture reviewer.

## 1. Problem

AEOM-level changes are, by governance, `aeom_improvement_proposals` (high tier). But there is **no tooling path to place one under a ledger**. `check_transition.py` refuses any transition without a `.aeom/ledger.json` walking up from the artifact [E1: `check_transition.py` §4], and `init_project.py` only scaffolds *product* projects via the `vision`/`overview` routes [E1: `init_project.py`]. The `aeom/` directory itself has no ledger. Consequence: an AIP (e.g. `AIP-aeom-core-001`) can be drafted and linted but **cannot be legally advanced through `draft → review → approved → frozen`**, because the state machine has nowhere to record the transition — and hand-creating a ledger is forbidden by `CLAUDE.md`. The methodology can therefore describe its own evolution but cannot execute it within its own rules.

## 2. Proposed change

Add a first-class registration path for methodology-level artifacts, without weakening any gate:

- **`init_aeom_ledger.py` (new script)** — creates `aeom/.aeom/ledger.json` (and `aeom/.aeom/proposals/`) exactly once, with a schema-valid genesis entry. Idempotent; refuses if the ledger already exists, mirroring `init_project.py`'s guard. This is the only sanctioned way the AEOM-level ledger comes into being.
- **`register_proposal` mode** — a proposal file dropped in `aeom/.aeom/proposals/` is registered with a `create → draft` entry (same shape `init_project.py` writes today), after which the *existing* `check_transition.py` governs it unchanged. No new state logic.
- **Reuse, not fork:** the artifact state machine, front-matter contract, high-tier authority (`named_human_owner_plus_architecture_reviewer`), and evidence rules all apply verbatim. This proposal only supplies the missing *entry point*, not a parallel governance track.

## 3. Why this is safe

It adds a ledger and a registration entry; it does not add or relax a single transition, guard, or authority. Every existing invariant — atomic state+ledger writes, monotonic seq, high-tier hard-block, no reasoning-engine approval — continues to hold. If anything it *strengthens* governance by bringing methodology changes (currently un-ledgered) under the same audit trail as project artifacts.

## 4. Open question

1. **Ledger scope:** one shared `aeom/.aeom/ledger.json` for all AIPs, or one ledger per proposal? Shared gives a single methodology audit trail (recommended); per-proposal isolates blast radius. Owner's call.

## 5. Path to acceptance

`review` (architecture + quality) → `revise` → owner + architecture-reviewer signoff → `frozen` → implement the two script additions → re-run `build_knowledge_index.py`. Once frozen and implemented, `AIP-aeom-core-001` can finally be registered and advanced under its own rules.
