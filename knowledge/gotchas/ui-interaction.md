# Gotchas — UI interaction and layout

- Handle every node/entity type the contract defines in every panel that shows "details"; a side panel resolved only one of ten node types (DIS-gov-graph-009).
- When a click spawns or changes an on-demand cluster, connect it visibly to what was clicked; a drill-down cluster floated with no edge back to its source (DIS-gov-graph-015).
- Id-parsing helpers must recognize every id prefix the app creates, and a "no match" result must not wipe the current view; clicking a node inside a cluster deleted that cluster (DIS-gov-graph-016).
- Do not duplicate id-resolution logic across components; two independent copies diverged (DIS-gov-graph-016).
- A restyle plan must schedule every screen explicitly; screens the plan never named kept the old layout (DIS-petcare-004).
- Check desktop layouts at desktop sizes before "done"; the owner found a desktop layout that wasted space and scrolled (DIS-petcare-007).
- Tailwind 4: map a token whose value is a CSS variable set below `:root` (a per-tenant theme injected with a `style` attribute on a wrapper) with `@theme inline`, not `@theme`. Plain `@theme` defines the token on `:root`, where the source variable is unset, so every element inherits an invalid value and the utility silently falls back (text came out black instead of the brand colour); a fetch-only check of the CSS cannot see it, a real browser can (DIS-gymkhata-009 F-10 smoke, 2026-12-04).
