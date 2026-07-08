---
artifact_id: AIP-aeom-core-004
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

# AEOM Improvement Proposal — Require Vendor-Doc Evidence Before Trial-and-Error for External API Integrations

> **STATUS: DRAFT — NOT APPLIED.** High-tier AIP; freeze authority is the named
> human owner plus an architecture reviewer, per `governance_rules.json`
> (`aeom_improvement_proposals` is a `hard_block` risk-tier criterion, human
> required, no reasoning engine may approve it). This file cannot yet be
> legally advanced through `check_transition.py` — `AIP-aeom-core-002`
> documents that no `aeom/.aeom/ledger.json` exists to record the transition;
> that gap is unresolved, so this proposal sits in `draft` exactly as
> `AIP-aeom-core-002`/`003` do, pending the owner's direct review.

## 1. Problem

On project `gov-graph`, `CON-gov-graph-001` froze a field-mapping table for
SubSquare/Subscan with `[E1]` ("measured evidence") tags — but the underlying
measurement was a single ad-hoc HTTP call confirming two field names existed
on an already-fetched object, never a check of the vendor's own published API
reference. Implementation then had to discover, by repeated trial-and-error
against the *real* API, across five separate Discoveries
(`DIS-gov-graph-003` through `DIS-gov-graph-008`) and one retracted spike
conclusion (`SPK-gov-graph-002`, corrected via a formal `change_request`):

- The real endpoint required a `User-Agent` header (bot mitigation), which a
  bare probe without one never revealed — it just 404'd, indistinguishable
  from a wrong path.
- A field guessed as `track` didn't exist; the real field was `origins_id`.
  This was misdiagnosed once already, as "heterogeneous data," before being
  correctly attributed to a wrong field name.
- A `User-Agent`-caused single success was wrongly generalized into a causal
  fix (retracted after a controlled 5x retest).
- No tracks endpoint could be found by guessing paths, so the architecture
  fell back to a static registry — when a real, documented
  `/api/scan/referenda/tracks` endpoint existed the whole time.
- Two more field names (`account` shape, vote/delegation endpoints) were
  guessed and shipped before the same official documentation was ever
  consulted — only after the owner told the implementer to "carefully look
  at the API first" was Subscan's own docs site (`support.subscan.io`)
  fetched, which answered every one of the above in minutes, from pages that
  were reachable and free the entire time.

**Root cause:** AEOM's evidence-class system already defines `[E2]` as
"primary source (user research, contract, regulation, **vendor doc**)"
[E2: `templates/PRODUCT_OVERVIEW.md` §"Evidence Classes"] — a category
*more* authoritative than `[E1]` ad-hoc probing for exactly this situation.
But nothing in `playbooks/spike.md`, `playbooks/produce.md`, or
`playbooks/discover.md` requires checking whether `[E2]` evidence is
available before relying on `[E1]` trial-and-error for a third-party API
dependency. The evidence-tagging discipline was satisfied on paper (every
claim had a tag) while the actual highest-quality, cheapest source of truth
went unconsulted for an entire implementation session.

## 2. Proposed change

Add an explicit, low-cost forcing function to the three playbooks that touch
external-API evidence gathering — no new template, no new state, no new
governance tier:

**`playbooks/spike.md`, under "Execution"** — add as the first bullet:
> Before any live probing: if the system under test is a third-party
> vendor/service, check whether it publishes official API documentation
> ([E2]). If it does, read it first — trial-and-error ([E1]) is a fallback
> for what documentation doesn't answer, not a substitute for reading it.

**`playbooks/produce.md`, under "Anti-patterns"** — add:
> Committing `[E1]` field-mapping or endpoint evidence for a third-party
> integration without first checking for official vendor API documentation
> (`[E2]`) — when a vendor publishes docs, skipping them in favor of
> ad-hoc probing is not a shortcut, it's a guess wearing an evidence tag.

**`playbooks/discover.md`, under "Scheduled gap analysis" checklist** — add
a bullet alongside the existing "Prior-project scan":
> **Vendor-doc scan:** for every external API/service dependency, has its
> official documentation actually been located and read (not just its
> marketing site or a plausible-looking guess at a docs subdomain)? An
> external dependency with no cited `[E2]` source is a gap, not a settled fact.

## 3. Why this is safe and low-cost

This adds a checklist item to existing playbook procedures; it does not
create a new artifact type, template, governance tier, or state-machine
transition. It doesn't mandate vendor docs exist (many don't) — only that
their *absence* be a recorded, evidence-tagged fact (`[A]`, routed to a
Spike) rather than silently skipped in favor of unrecorded guessing. Every
existing invariant (evidence tagging, freeze gates, Discovery logging) is
unchanged; this only raises the bar on what counts as having *tried* to find
`[E2]` evidence before settling for `[E1]`.

## 4. Open question

1. **Retroactive scope:** should already-frozen artifacts across other
   projects be re-audited for `[E1]`-only external-API claims that have an
   available `[E2]` source, or does this apply only to newly-produced
   artifacts going forward? Recommended: forward-only — retroactive audits
   are a separate, explicit decision given the cost of re-opening frozen
   knowledge. Owner's call. Blocking? No.

## 5. Path to acceptance

`review` (architecture + quality) → owner + architecture-reviewer signoff →
`frozen` → apply the three playbook edits in §2. Same blocked-on-tooling
caveat as `AIP-aeom-core-002`/`003`: cannot legally reach `frozen` until an
`aeom/.aeom/ledger.json` exists (`AIP-aeom-core-002`'s unresolved proposal)
or the owner directs an alternative registration path.
