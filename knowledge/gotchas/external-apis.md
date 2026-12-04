# Gotchas — external APIs

- Never derive an endpoint path from naming patterns; take it from vendor docs and a captured response — the list paths guessed for SubSquare were wrong (DIS-gov-graph-003).
- Never call an endpoint that is not in the vendor docs; one "account referenda" endpoint was invented during implementation and does not exist (DIS-gov-graph-009).
- Check auth requirements against a real unauthenticated call before choosing a provider; Subscan needed an API key the plan assumed it did not (DIS-gov-graph-004).
- Field names and types come from a real response, never from memory; two guessed fields were wrong (DIS-gov-graph-005), and a later "heterogeneous data" theory built on guesses was also wrong (DIS-gov-graph-007).
- Free tiers gate endpoints and rate-limit bursts with inconsistent 403/429 codes; capture both as error fixtures and design for them up front (DIS-gov-graph-010, -012, -014).
- An empty result from a source that should have data is a defect signal, not "no data" — the queried storage had moved elsewhere (DIS-gov-graph-013).
- Unknown enum/state strings must degrade visibly (show as-is, log), never throw and get skipped by a per-item catch — that combination blanked the whole canvas (DIS-gov-graph-006).
- Independent requests must fail independently (allSettled + per-part error UI); one 429 made a whole panel fail (DIS-gov-graph-010).
- E2E suites that mock every route cannot catch any of the above; keep at least one live run per external service before "done" (gov-graph e2e/mockRoutes.ts; AIP-aeom-core-008).
- Before promising "the provider never sees X", send a real message containing a marker and read it back through the provider's own log API; Brevo stored every email body, link included, and its tracking cannot be switched off on the account (DIS-gymkhata-002).
- A 2xx from a send API means accepted, not delivered: Brevo answered 201 and rejected the send later as an event, so read failures from the provider's events (DIS-gymkhata-002).
