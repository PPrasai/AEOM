# Gotchas — offline-first clients and sync

- Old installed clients will receive record types they do not know; the pull path must skip-and-keep unknown types, not throw — one unknown type aborted the whole pull transaction and stopped sync on every old client (DIS-petcare-003).
- "Additive" schema changes are additive for fields, not for new record types or enum values; state the rule per kind of change in the contract (DIS-petcare-003).
- Unknown enum values in schedules/recurrences must degrade visibly; an unknown kind silently produced no due items (DIS-petcare-003).
- An offline outbox that merges updates into an earlier unsent entry can reorder a reference ahead of the record it names, and the server then drops the write. Append such an update instead of merging it. End a push batch before a second entry for the same record. Keep an unsent create that a queued entry still references (DIS-petcare-018 #12, #18, #19).
- When a normalisation step rewrites a legacy field into a new shape, check what old readers receive from the first deploy, not from the first client that writes the new shape (DIS-petcare-019).
