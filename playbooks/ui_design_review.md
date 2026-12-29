# Proposed design review for UI projects

A person can agree with a feature list and still be unable to use the result. Let the owner try the proposed workflow while the product scope is cheap to change.

## Where the decision belongs

For a product with a human-operated interface, add one required design decision between the draft Product Overview and owner scope signoff (AIP-011). The order is discovery with sketches, draft overview, design review, revised scope card, scope signature, then the usual freeze checks. The owner can make both decisions in one conversation. Record each separately.

This applies to mobile, web, desktop and operator interfaces. For a headless service or library record why it has no user journey and continue through normal planning. For a mixed project review the human-facing part. For an existing signed product, use change control for affected journeys. Preserve prior signatures and unaffected work.

## What the planner does

1. During discovery identify the roles, their goals, devices, constraints and the decision most likely to change the product. Show contrasting rough approaches to that decision while drafting the overview. No approval is needed for sketches. If a single approach is viable, record the constraint.
2. Build a disposable, navigable prototype with invented data. Cover the essential journeys on the intended surfaces, including a failure and recovery. Label simulations, unavailable operations and missing evidence. Avoid live integrations and private data. Continue independent feasibility, accessibility, privacy and recovery work in parallel.
3. Give a representative user a goal without navigation instructions. Ask them to start from the normal entry, finish, describe what changed, identify anything pending and recover from a mistake. Check each role affected by a handoff. Record observed behavior separately from planner predictions. If only a proxy walkthrough was possible, label it and show the residual risk to the owner.
4. Walk the navigation graph in both directions. Check for unreachable screens, misleading actions, focus loss on return, hidden data shown as zero, unreadable scaling, and controls that depend on color or a pointer. Exercise empty, populated, delayed and failed states where relevant. Fix and retry failed critical tasks. A pass count cannot turn a failure into a pass.
5. Show the owner the exact revision, observed difficulties, remaining risks, and what each choice would add or remove from scope. Ask which direction to adopt, revise or abandon. Preserve their decision and the revision identifier. Silence, an agent verdict and a signed scope card alone do not establish design approval.

## How to proceed

- **Revise** the affected journeys and retry. If the product premise changes, return to discovery and update the vision through the applicable change process.
- **Accept** the named direction. Reconcile every action and outcome with a scope cell or an explicit exclusion. Identify changes to roles, permissions, data, recovery and acceptance examples. Show the revised card before asking for the existing scope signature. Resolve or remove failed critical paths before committing their scope.
- **Pause** dependent commitments while a decision is missing. Continue independent work. A new technical constraint that changes the user outcome reopens only affected journeys. A cosmetic adjustment within the accepted direction needs no new gate.

The reference informs screen contracts and acceptance tasks. It cannot prove feasibility, authorize a build or replace the running-product evaluation and UI quality checks in AIP-010. Keep it separate from production sources.

## Review record to copy into project planning

| Field | Evidence |
| --- | --- |
| Applicability | Surfaces and roles or reason for exemption |
| Alternatives | Decision at risk, options tried and tradeoffs |
| Reference | Revision, local location, device sizes and simulated behavior |
| Task | Role, entry, goal, observable result, failure and recovery |
| Evidence | Who tried it, observed result, fixes, retest and residual risk |
| Owner decision | Exact words, date, revision and exclusions |
| Scope delta | Added, changed or dropped cells and linked acceptance examples |
| Follow-up | Open risk, accountable role and trigger to revisit |

## Worked example

A dispatcher assigns a job while offline. A local check mark makes them believe the driver has received it. Compare a single completion button with separate queued and acknowledged states. Ask the dispatcher when they can stop following up. Ask the driver what accepting the job will change. Disconnect, retry and reconnect. If the owner chooses the second design, add acknowledgement, retry and duplicate prevention to the draft scope. Leave live delivery reliability to a separate proof.

## Adoption checks

| Case | Expected planning outcome |
| --- | --- |
| New UI, sketches only | Continue discovery. Hold scope signoff. |
| Accepted prototype, unsigned scope | Reconcile the card. Hold overview freeze. |
| Approval for an older revision with a different user outcome | Revisit the changed journey and keep the earlier record. |
| Existing signed scope gains a new role | Review its journeys and use change control. |
| API only | Record exemption. No design stop. |
| Approved direction with simulated delivery | Carry a feasibility check forward. No implementation or test credit. |

This proposal describes a planning procedure. Adoption would require aligning the planning entry points, the autonomous planning pause rule and the scope signoff checks. Before enabling enforcement, test the cases above against new and existing projects and preserve historical signoffs. Track which scope changes the review catches, later interaction rework, and time spent reviewing.
