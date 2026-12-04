---
artifact_id: AIP-aeom-core-008
artifact_type: aeom_improvement_proposal
project: aeom-core
version: 0.1.0
state: frozen
risk_tier: high
depends_on: ["AIP-aeom-core-007"]
supersedes: null
owners: ["Parikshit"]
open_questions_remaining: 0
---

# AEOM Improvement Proposal — External Reality: Captured Fixtures, Runtime Schemas, Live Checks

> Applied on the owner's explicit session instruction (2026-11-23) [E2]. Extends AIP-aeom-core-004
> (vendor-doc evidence) from "read the docs" to "prove the shape with a real response, and keep
> proving it". Registered under the AIP-002 path.

## 1. Findings

1. **External APIs were the largest defect class:** 8 of gov-graph's 15 discoveries — guessed
   list paths (003), undocumented key requirement (004), guessed fields (005), a wrong theory built
   on guesses (007), free-tier 403/429 walls (010, 012, 014), storage that had moved chains (013)
   [E1: knowledge/INDEX.md].
2. **Reconstructed fixtures were accepted as evidence.** DIS-gov-graph-002 records building and
   testing the adapter "against a reconstructed fixture" because no live response was captured;
   later discoveries corrected it [E1].
3. **Mocked end-to-end tests certified broken integrations.** gov-graph's e2e suite routes every
   request through `e2e/mockRoutes.ts` [E1: repository listing], so the whole integration class
   above was invisible to it.
4. **Silent failure amplified it:** an unknown state string threw, a per-item catch skipped it,
   the query returned a successful empty list, and the canvas went blank with no error (DIS-006);
   an empty RPC result was taken as "no data" (DIS-013) [E1].

## 2. Changes (exact)

| # | File | Change |
|---|---|---|
| 1 | `schemas/external_deps.schema.json`, `templates/external_deps.json` (new) | `.aeom/external_deps.json`: every service (base URL, auth source — never the secret, docs URL, limits) and endpoint (method, path, real fixture, error fixtures, runtime schema location). Empty list needs a `none_reason`. Synthetic fixture only with a `synthetic_waiver` naming a frozen Discovery. |
| 2 | `scripts/check_fixtures.py` (new) | `validate`: fixture exists with `_capture` provenance (url, method, captured_at, http_status, source); refuses synthetic/reconstructed sources; main fixture 2xx, error fixtures 4xx/5xx; warns when >120 days old or limits unknown; `--require-schemas` refuses a missing runtime-schema file/symbol. `capture`: performs the real request and writes the fixture with provenance; never stores request headers (credentials). |
| 3 | `templates/CONTRACT.md` | New §7 External Reality Binding & Failure Semantics (fixture, error fixtures, runtime schema, visible behaviour per failure); instruction 7: a shape never seen in a real response is `[A]` and cannot freeze. Review Log becomes §8. |
| 4 | AIP-007 integration | `acceptance.py validate` requires error/empty-state items and a `requires_live` item when services exist; `build_gate --stage done` requires `checks.live` and fixtures with runtime schemas; `build_session readiness` requires valid fixtures; evaluator playbook forbids satisfying live items with mocks. |
| 5 | `playbooks/implement.md` §3, `knowledge/gotchas/external-apis.md`, `polkadot.md` | Parse-never-cast at boundaries, visible degradation of unknown values, no silent emptiness, partial failure stays partial, never invent endpoints — each tied to the discovery that taught it. |

## 3. Why this is safe

- Adds refusals and provenance only; no existing fixture or artifact is rewritten.
- The one networked command (`capture`) is explicit, user-invoked, and stores no credentials;
  all validation stays offline and deterministic.
- A waiver path exists for services that cannot be reached during planning, but it requires a
  frozen Discovery and still demands a live check before "done" — the risk is recorded, not hidden.

## 4. Validation (results — [E1], device VM, 2026-11-23; recorded before submit)

Validation script: `tests/test_build_loop.py`.

| Run | What | Result |
|---|---|---|
| 1 | DIS-gov-graph-002 replay: fixture with `source: "reconstructed from DIS notes"` | refused |
| 2 | Real-capture fixture with runtime schema present (`--require-schemas`) | accepted |
| 3 | Runtime schema symbol removed | refused, names the symbol |
| 4 | `capture` against a real service (GitHub `/zen`, `AEOM_TEST_NETWORK=1`): HTTP 200 recorded with provenance, then `validate` accepts it | pass |
| 5 | Suite with external services but no error/empty item; no live item | both refused by `acceptance.py validate` |
| 6 | Done gate requires live checks and live-verified items | red until live item marked `--live`, then green |

## 5. Review Log

| Date | Reviewer domain | Verdict | Issues raised (IDs) |
|---|---|---|---|
| 2026-11-23 | architecture | approve | none — reality evidence becomes a declared, validated input of the contracts phase, consistent with AIP-004 and the Spike capability; no new authority. |
| 2026-11-23 | security | approve | none — `capture` drops request headers so credentials never land in fixtures; manifest records the credential source, not the secret. |
| 2026-11-23 | quality | approve | none — §4 includes a replay of the exact gov-graph failure (reconstructed fixture) being refused, and one real network capture. |
