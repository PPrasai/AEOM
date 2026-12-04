# Gotchas — Polkadot / Substrate

- Governance, staking and balances state moved from the Relay Chain to Asset Hub (migration completed 2025-11-04); query Asset Hub RPC — the Relay Chain still lists the pallets but their storage is empty (DIS-gov-graph-013).
- Pallets present in metadata do not prove storage lives there; verify with a count query against known data before building on an endpoint (DIS-gov-graph-013).
- Subscan's free tier blocks some referenda endpoints (delegates, account-filtered referenda); plan on-chain RPC queries for those (DIS-gov-graph-012, -014).
