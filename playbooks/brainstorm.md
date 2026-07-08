# Playbook — Brainstorm

**Question this capability answers:** *"What are the possible ways to solve this, and which trade-offs do we prefer?"*

**Boundary:** Brainstorming resolves **known** open questions (ambiguities already surfaced). Hunting **unknown** unknowns is Discovery (`playbooks/discover.md`). Producing final architecture is Produce. Brainstorm outputs a Feasibility Matrix or Options Summary — never a decision that skips governance.

## Inputs
- Vision §4 ambiguities and/or Product Overview §9 open questions
- Frozen upstream artifacts (cite by ID)
- Relevant prior-project institutional knowledge (`[E3]` sources)

## Q&A Loop procedure (vision-document route)
1. Rank open questions by **decision leverage**: how much downstream work each answer unblocks or invalidates.
2. Batch ≤ 5 questions per iteration (`workflow_routing.json` V2 config). For each: state why it matters, offer 2–4 candidate answers with trade-offs, and a recommended default. Never ask a question whose answer is already derivable from provided material — derive it and confirm instead.
3. Record every resolution in FEASIBILITY_MATRIX §7 with who decided and on what evidence.
4. Exit when blocking questions = 0, or escalate the unresolved list to the named owner after max iterations.

## Options exploration procedure
1. Minimum 3 credible options per decision. Fewer means missing knowledge → log a Discovery.
2. Score options only against drivers traced to Product Overview constraints.
3. Tag every judgement with an evidence class. `[A]`-only decisions must be routed to Spike.
4. Present rejected options with the reason they lost — permanent institutional knowledge.

## Anti-patterns (Harness flags these)
- Recommending a stack from familiarity/popularity rather than traced constraints.
- Converging on the first viable option without exploring the space.
- Asking the human questions that evidence can answer.
