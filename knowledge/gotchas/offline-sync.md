# Gotchas — offline-first clients and sync

- Old installed clients will receive record types they do not know; the pull path must skip-and-keep unknown types, not throw — one unknown type aborted the whole pull transaction and stopped sync on every old client (DIS-petcare-003).
- "Additive" schema changes are additive for fields, not for new record types or enum values; state the rule per kind of change in the contract (DIS-petcare-003).
- Unknown enum values in schedules/recurrences must degrade visibly; an unknown kind silently produced no due items (DIS-petcare-003).
