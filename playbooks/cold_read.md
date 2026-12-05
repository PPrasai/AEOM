# Playbook — Cold read

**Question this step answers:** *"What would the implementer have to guess?"* Adopted by AIP-aeom-core-011.

**Why:** plan errors that reach the build cost a sprint each. One build logged 170 implementer findings in its
first 42%: named but unbound knobs, sentences with two readings, artifacts that disagreed. A cold read finds
them while the plan can still change for free.

## When

In the contracts phase (routing step C4b), after the acceptance suite, the specification and the sprint
contracts are drafted, and before the specification freezes. Once per slice. Again for a slice whose plan
changed after it was read: readiness checks the read against the current specification version and suite hash.

## Procedure

1. **Build the pack.** `python aeom/scripts/context_pack.py build --project <dir> --slice <name>`. The pack is
   what the implementer will be given: the slice's acceptance items, the sections of the frozen artifacts that
   name its ids, the stack packs. Note the pack size it reports; a pack that is most of the artifacts means
   rules are restated instead of cited by id.
2. **Read it cold.** A fresh subagent on the **implementer's model class**, given the pack and the sprint
   contracts of the slice and nothing else: no planning conversation, no HANDOFF, no access to the planner's
   reasoning. Its brief: "You will build this slice. List every question you would have to answer by guessing.
   For each: where it arises, and whether it is an ambiguity, a contradiction between two places, a missing
   rule, or a command or tool that cannot work as written. Do not propose designs."
3. **Answer each question in the plan.** Fix the artifact (it is in draft or revise), or point to where the
   plan already answers it, or leave it to the implementer on purpose and say why that is safe. A question the
   plan cannot answer without the owner is a blocking open question.
4. **Record.** Write the questions with their outcome to a JSON file and run
   `python aeom/scripts/cold_read.py record --project <dir> --slice <name> --questions <file> --actor <model>`.
   Readiness needs a record with no open question for every slice.
5. **Contradiction review.** One reviewer per capability reads that capability's pack for places where two
   artifacts disagree (`playbooks/review.md`), and `context_pack.py ids` lists rules stated in more than one
   artifact.

## Rules

- The reader never sees the planner's context. A reader that knows the intent cannot find what is unwritten.
- An empty list is a legal result, and a suspicious one on a first read.
- Count the questions by kind (`cold_read.py status`). The dominant kind says what the next plan must settle
  earlier; propose it to the Knowledge Manager.
- Lightweight profile: one read of the whole plan (slice "all") is enough.
