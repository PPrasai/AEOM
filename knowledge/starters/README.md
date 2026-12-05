# Stack starters

A starter is a green walking skeleton for one stack: the toolchain, the gate scripts and the empty layers, with
its `build.json`. A new project on that stack starts from it, so slice 0 is not spent on the toolchain again
(one project's slice 0 took 6.7 hours, with a full gate red on a package-manager flag and a missing generator).
AIP-aeom-core-011; tool: `python aeom/scripts/starter.py`.

- **Save one:** when a project's slice 0 is accepted, `starter.py snapshot --project <dir> --ref <commit> --name <stack>`.
  The snapshot is `raw`: it still carries the source product's names and domain.
- **Prune it** to the toolchain before the first reuse, then set `"status": "pruned"` in its manifest.
- **Use one:** `init_project.py … --starter <name>` (or `starter.py apply`), bind `.aeom/build.json`, then
  `build_session.py toolchain-proof`.

Starter trees hold one project's code. They are local to this workspace and are not published: `*/tree/` is
git-ignored; only manifests are tracked.
