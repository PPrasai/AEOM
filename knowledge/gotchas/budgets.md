# Gotchas — size and performance budgets

- Run budget checks in the full gate on every slice, and record how much budget each slice may use; earlier slices used 99% of a precache budget, so no later slice could fit (DIS-petcare-006).
- Make sure the budget script measures what the baseline measured; duplicated precache entries were double counted (DIS-petcare-006).
