# Gotchas — PostgreSQL

- Two transactions that each delete the other's pending row and insert into the same unique index deadlock (40P01); serialise per key with `pg_advisory_xact_lock(hashtext(lower(key)))` — without it 13 of 13 parallel confirms failed (SPK-gymkhata-006 nolock control).
- A `SECURITY DEFINER` function with `search_path = pg_catalog, app, pg_temp` cannot see `public` types or tables unqualified; write `public.<name>` (CON-gymkhata-001 v0.6 build).
- A role calling a definer function in schema `app` still needs `USAGE` on `app` (42501 otherwise) (CON-gymkhata-001 v0.6 build).
- A citext key hashed for an advisory lock must be lowercased first; `hashtext` sees the original spelling (AS-gymkhata-001 review ASW-13).
