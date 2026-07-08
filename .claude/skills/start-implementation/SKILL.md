---
name: start-implementation
description: >-
  Builds a planned project into working, verified software — the second, you
  initiate it step after planning is done. Use only when the user explicitly
  starts a build: "/start-implementation", "build it", "implement the plan",
  "start building this project", or launching a build after reviewing the plan
  from /start-project. It runs the AEOM harness itself (no manual commands):
  verifies the project is implementation-ready (upstream artifacts frozen,
  contracts machine-validatable, every quality-attribute scenario backed by an
  executable check), then builds capability by capability against the frozen
  contracts, running validation constantly and stopping to log and escalate any
  Discovery. Works from the aeom-projects root against any target project. It is
  the deliberate build gate: never start it automatically or as a continuation of
  planning — only on the user's explicit go.
---

# /start-implementation — plan to working software

Turns a planned, implementation-ready project into real, verified code. This is
the one step that stays in your hands: I run it **only** when you explicitly say
go, never as an automatic follow-on from planning. I run every tool myself — you
never touch a terminal.

## Precondition gate (I refuse if it is not met)

Before writing any code I verify — and tell you what I checked — that the project
is genuinely implementation-ready, per
`workflow_routing.json#phases.implementation` and
`governance_rules.json#model_tiering.implementation_phase.preconditions`:

1. Every artifact a build task depends on is `frozen` or later (from the ledger).
2. Contracts are machine-validatable (their OpenAPI/schema checks execute).
3. Every quality-attribute scenario has an executable verification check — if one
   is missing, I create it first; without it, that work cannot reach `verified`.
4. You have explicitly initiated the build.

If a precondition fails I stop and report it rather than partially starting.

## How I build

1. **Order the work** from the frozen implementation strategy and contracts,
   capability by capability. I never invent scope beyond frozen knowledge.
2. **Write code into the project's `src/`**, realizing the contracts — the specs
   are the source of truth, the code serves them.
3. **Validate constantly.** I run the executable checks named in the artifacts —
   schema/OpenAPI validation, tests, linters, security scans — as I go.
   Deterministic results are not overridable by reasoning.
4. **Move state only through `check_transition.py`:** `frozen → implemented` with
   evidence linked in the ledger; `implemented → verified` only when the named
   checks pass. Opinion never grants `verified`.
5. **A mid-build discovery stops the loop.** Hit an undocumented constraint,
   missing requirement, or a spec reality contradicts? I do not patch silently
   and do not rewrite a frozen decision in code — I log a `DISCOVERY`, and route
   it: a blocking one pauses the affected work until the impacted artifact's
   `change_requested` cycle completes or governance records accepted risk.
   Changing frozen knowledge goes through `raise_change_request`.

## Model tiering

Building runs fine on a cost-efficient model because the deterministic gates
carry correctness. I escalate back to a stronger model or to you when a Discovery
is logged, a Trade-off Record opens, a high-tier change is requested, or the same
check fails three times running.

## Hard rules

- Never start without your explicit go and a passing precondition gate.
- Never merge spike code into the build; never change frozen knowledge from
  inside the code — raise a change request instead.
- Deterministic truth before reasoning; state only via `check_transition.py`; the
  repo is authoritative.

## Report

Progress by capability, checks passing/failing, Discoveries raised and their
status; finish with which artifacts reached `verified`, what runs in `src/`, and
anything escalated back to you.
