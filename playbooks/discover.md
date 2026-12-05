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
- **Reality check (AIP-aeom-core-008):** every external endpoint the design relies on has a real captured response; any shape, auth rule or rate limit not seen in a real response is an assumption to spike.

### 2. Mid-implementation discovery (continuous)
When implementation encounters an undocumented constraint or missing requirement:
1. **Pause** the affected implementation loop (`implementation_paused: true`).
2. Instantiate `templates/DISCOVERY_LOG.md`; record observed facts (evidence-tagged) separately from proposed fixes.
3. Governance triages per `governance_rules.json#discovery_governance` (blocking: triage within one business day).
4. If an upstream frozen artifact is impacted, the Discovery becomes the evidence for its `change_requested` transition.
5. Resume only when the resume condition in Discovery §5 is met.
6. **(AIP-aeom-core-007)** Classify `root_cause` and `found_by`. When the discovery freezes, if its §6 lesson generalizes, append one line to the named `aeom/knowledge/gotchas/<pack>.md` citing the DIS id (low-tier, per `governance_rules.json#gotcha_governance`). If it was found by the owner or in production, add the missing acceptance item class to the suite. If the lesson is a general UI standard rather than a defect, propose it as a baseline line instead (harvest step, `knowledge/baselines/README.md`).

## Rules
- Never patch around missing knowledge silently — that is AEOM's primary failure mode.
- A Discovery states facts; governance decides actions. Keep observation and proposal separated.
- Discoveries are permanent institutional knowledge, retained even when rejected.
