# Caddy (v2) gotchas

## A wildcard on-demand site captures the named hosts under it [E1: GymKhata DEF-013, 2026-12-06, reproduced on caddy 2.11.8]

**Symptom.** One site block was `https://*.example.app, https:// { tls { on_demand } }`. Below it sat named sites `auth.example.app` and `www.example.app`, each meant to get a managed certificate. Those named hosts never got one. The handshake failed with TLS alert 80. The log showed the on-demand `ask` endpoint being consulted for them, and it refused because the app behind it was not deployed yet. `caddy adapt` showed the named hosts in the managed policy, so reading the config did not reveal it.

**Cause.** At handshake time Caddy matches the wildcard on-demand site for every host under that wildcard, named or not.

**Fix.** Make the last catch-all a plain `https:// {`, with no `*.domain` beside it. Tenant hosts still get on-demand certificates through the catch-all, and named hosts keep their managed ones.

**Check.** After any Caddyfile change, run a TLS handshake against each named host with SNI. Expect a certificate from a public CA, not just an HTTP status: `live_guard.py check` does this. Reproduce config questions locally with the same Caddy version, `local_certs` and `output discard`, never on the live server.

## The live Caddyfile is shared

Every project's sites, the global options and the `on_demand_tls ask` all live in one file. Keep a dated backup before each change (`Caddyfile.before-<change>`), validate the merged file with `caddy validate` on the same version, and run `live_guard.py snapshot` before and `check` after (playbooks/live_change.md).
