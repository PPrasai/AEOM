# Gotchas — React and client state

- Zustand selectors must return stable values: select primitives, or wrap object/array selectors with `useShallow`; a selector building a new value each render caused an infinite render loop (DIS-gov-graph-009).
- Errors swallowed inside a query function turn into "successful empty" results that show neither loading nor error UI; let the query fail, or return an explicit partial-result shape (DIS-gov-graph-006).
