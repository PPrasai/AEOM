# Gotchas — Better Auth (measured on 1.7.27 over PostgreSQL)

- Guard `/link-social` and `/unlink-account` yourself; the first needs only a session (`sensitiveSessionMiddleware`) and the second any session younger than `freshAge` (default 1 day), so a stolen session can attach or remove a sign-in method (SPK-gymkhata-006 T16b).
- `/unlink-account` takes the account **row id**, not the provider's account id, and refuses the last method with `FAILED_TO_UNLINK_LAST_ACCOUNT` (SPK-gymkhata-006 T16b).
- `requireEmailVerification` also blocks username sign-in; a username/desk account with an unverified placeholder address cannot sign in (SPK-gymkhata-006).
- `disabledPaths` matches exact paths only; list every variant you mean to disable and test each (SPK-gymkhata-006).
- The built-in reset redirect carries the token in a query string, and reset identifiers are stored in plain text by default; set `verification.storeIdentifier: { hash }` and move tokens into a URL fragment consumed by POST (SPK-gymkhata-006 T10, control).
- `databaseHooks.*.after` and endpoint `hooks.after` run after commit; anything that must be atomic with the write needs compensation or its own transaction (SPK-gymkhata-006).
- `runWithTransaction` commits on its own connection; a multi-step write that must be atomic with your own SQL has to be your own transaction on one connection (SPK-gymkhata-006).
- Without `baseURL` the origin is derived from the request; refuse to boot when it is missing (SPK-gymkhata-006).
- `internalAdapter.findUserByEmail` returns no accounts unless called with `{ includeAccounts: true }` (SPK-gymkhata-006).
- OAuth sign-in looks up the owner of the (provider, account id) pair before any address match; implicit-linking rules apply only when no linked owner exists (source `oauth2/link-account.mjs`, PO review PT7-2).
