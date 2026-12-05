# Playbook — Discover

**Question this capability answers:** *"What have we forgotten?"*

**Boundary:** Discovery hunts **unknown** unknowns — missing requirements, hidden assumptions, missing APIs, architectural opportunities. Resolving already-known open questions is Brainstorm.

## Two modes

### 1. Scheduled gap analysis (e.g. routing step A2)
Sweep a draft artifact against structured checklists:
- **Requirement coverage:** does every Product Overview capability trace to architecture/spec sections, and vice versa?
- **Assumption audit:** hunt untagged claims and implicit assumptions (defaults, "obviously", unstated failure modes).
- **Interface completeness:** every component interaction named in §3 has a contract planned in §7?
- **Constraint echo:** does every PO §6 constraint leave a visible mark on the architecture? A constraint with no consequence is either unhandled or unnecessary — both are findings.
- **Prior-project scan:** search institutional knowledge (frozen TORs, discoveries, spike reports from past projects) for known failure patterns matching this design — including every pack in `aeom/knowledge/gotchas/`.
- **Scope matrix (AIP-aeom-core-011):** does the design introduce a role, a thing or a lifecycle event the matrix does not answer (an admin, an audit record, an expiry)? Add the cells; a new in-scope cell needs the owner's sign-off again.
- **Stated twice:** `context_pack.py ids` lists rules that head a table row in more than one artifact. Keep one, cite it by id from the other.
- **Reality check (AIP-aeom-core-008):** every external endpoint the design relies on has a real captured response; any shape, auth rule or rate limit not seen in a real response is an assumption to spike.

### 2. Mid-implementation discovery (continuous)
When implementation encounters an undocumented constraint or missing requirement:
1. **Pause** the affected implementation loop (`implementation_paused: true`).
2. Instantiate `templates/DISCOVERY_LOG.md`; record observed facts (evidence-tagged) separately from proposed fixes.
3. Governance triages per `governance_rules.json#discovery_governance` (blocking: triage within one business day).
4. If an upstream frozen artifact is impacted, the Discovery becomes the evidence for its `change_requested` transition.
5. Resume only when the resume condition in Discovery §5 is met.
6. **(AIP-aeom-core-007)** Classify `root_cause` and `found_by`. When the discovery freezes, if its §6 lesson generalizes, append one line to the named `aeom/knowledge/gotchas/<pack>.md` citing the DIS id (low-tier, per `governance_rules.json#gotcha_governance`). If it was found by the owner or in production, add the missing acceptance item class to the suite. If the lesson is a general UI standard rather than a defect, propose it as a baseline line instead (harvest step, `knowledge/baselines/README.md`).

7. **(AIP-aeom-core-011)** Classify `change_class` (defect, gap, new_wish) and `found_in` (planning, build, release). If a knowledge entry already described it, set `matches_entry`: it is a repeat mistake. Propose the lesson with `knowledge.py propose`.

### Finding or Discovery? (AIP-aeom-core-011)
- A **finding** is a small plan correction the implementer may decide alone, inside a frozen contract: an unbound knob, an ambiguous sentence, a detail two artifacts disagree on. Log it with `findings.py add` and carry on.
- A **Discovery** is missing or wrong knowledge that changes scope, a contract or a user flow, or anything irreversible. Pause and log it as above.
- Unsure which: it is a Discovery. A decision that `governance_rules.json#decision_rights` gives to the owner is raised with `findings.py escalate`.

## Rules
- Never patch around missing knowledge silently — that is AEOM's primary failure mode.
- A Discovery states facts; governance decides actions. Keep observation and proposal separated.
- Discoveries are permanent institutional knowledge, retained even when rejected.
