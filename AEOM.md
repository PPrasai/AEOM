# Agentic Engineering Operating Model (AEOM)
**Version:** 1.1 (Foundational Draft)

---

# Abstract

The Agentic Engineering Operating Model (AEOM) is a methodology for AI-assisted software engineering.

It is not an SDLC, a prompt engineering framework, or an autonomous coding system.

AEOM defines how engineering knowledge is created, refined, validated, governed, and transformed into software through disciplined engineering practices.

The central belief of AEOM is simple:

> **Software is the final artifact. Engineering knowledge is the primary artifact.**

Rather than optimizing prompts, AEOM optimizes engineering itself.

Every implementation should become more predictable because the engineering knowledge preceding it becomes progressively more complete, reviewed, validated, and evidence-driven.

The objective is not to replace engineers.

The objective is to build engineering systems that continuously improve themselves.

---

# Philosophy

Traditional software engineering revolves around source code.

AEOM revolves around engineering knowledge.

Source code represents one implementation of engineering decisions.

Engineering knowledge represents the accumulated understanding of the system.

Every important engineering decision should become:

- explicit
- reviewable
- versioned
- reusable
- evidence-backed

Implementation should realize engineering knowledge—not invent the product.

Whenever implementation uncovers missing knowledge, that discovery should improve the engineering knowledge itself.

Every project should therefore leave both the software and the engineering methodology in a better state than before.

---

# Core Objectives

AEOM optimizes for five goals.

## 1. Minimize Ambiguity
Remove uncertainty before implementation begins.

## 2. Discover Unknowns Early
The earlier uncertainty is discovered, the cheaper it is to resolve.

## 3. Continuously Improve Engineering Knowledge
Engineering documentation should evolve alongside implementation.

## 4. Maximize Autonomous Engineering
Routine engineering work should become increasingly automatable while preserving human oversight for high-risk decisions.

## 5. Preserve Institutional Knowledge
Engineering experience should accumulate across projects rather than being lost when a project ends.

---

# Core Principles

## Knowledge Before Code
Engineering knowledge always precedes implementation.

## Evidence Before Opinion
Engineering knowledge evolves through evidence, not assumptions.

## Review Before Merge
Engineering work should be challenged before implementation becomes expensive.

## Deterministic Truth Before Reasoning
Whenever deterministic tooling can verify correctness, it should take precedence over reasoning.

## Progressive Refinement
Knowledge becomes increasingly precise over time.

## Progressive Freezing
Engineering artifacts become progressively harder to change as confidence increases.

## Continuous Learning
Every project should improve future projects.

---

# The Three Pillars

Every AEOM project consists of three independent systems:

    [Engineering Knowledge]
             +
    [Engineering Harness]
             +
       [Implementation]

Each pillar has a distinct responsibility.

---

# Pillar 1 — Engineering Knowledge

Engineering Knowledge is the primary source of truth.

Examples include:
- Vision
- Product Overview
- Architecture
- Specifications
- Use Cases
- User Stories
- API Contracts
- OpenAPI Specifications
- Database Schema
- State Machines
- Verification Plans
- Test Plans
- Architecture Decision Records
- Deployment Strategy

Source code implements engineering knowledge. It never replaces it.

---

# Pillar 2 — The Harness

## Definition

The Harness is the engineering operating system.

It is not a prompt, an AI model, a workflow, a repository, or an agent.

It is the orchestration layer responsible for coordinating engineering work. The Harness determines:
- what work should happen next
- what knowledge is required
- which capabilities participate
- what validations execute
- when governance is required
- how discoveries evolve engineering knowledge

The Harness owns the engineering process. Reasoning engines operate inside the Harness.

## Responsibilities

### Planning
Transform product vision into an end-to-end engineering plan. Planning focuses on complete product capabilities rather than isolated documents.

### Context Engineering
Construct the minimum deterministic engineering context required for each task.

### Capability Orchestration
Coordinate engineering capabilities (Produce, Review, Validate, Discover, Spike, Brainstorm).

### Validation
Execute deterministic verification whenever possible.

### Governance
Manage approvals, authority, conflicts, and engineering state.

### Knowledge Evolution
Capture discoveries and continuously improve engineering knowledge.

---

# Pillar 3 — Implementation

Implementation realizes engineering knowledge.

Implementation is expected to generate:
- software
- evidence
- mid-implementation discoveries
- measurements
- lessons learned

Implementation therefore improves both the product and the engineering knowledge.

---

# Engineering Capabilities

AEOM models engineering as reusable capabilities rather than specialized AI agents.

## Brainstorming
Explores options, aligns engineering preferences, and evaluates feasibility before formal artifacts are produced. 

Brainstorming asks:
> *"What are the possible ways to solve this, and which trade-offs do we prefer?"*

Examples:
- resolving requirements ambiguities
- comparing architectural patterns
- evaluating technical feasibility
- aligning language or framework preferences

Brainstorming outputs a structured `Feasibility Matrix` or `Options Summary`. It does not produce final architecture.

## Produce
Creates engineering artifacts (Architecture, Specifications, Contracts, Implementation, Documentation) based on prior brainstorming and decisions.

## Review (Specialized Reviewers)
Reviews engineering artifacts from strict, isolated domains. Produces Issues, Risks, and Suggestions. Reviewers never silently modify engineering knowledge.

## Validate
Executes objective verification (Tests, Linters, OpenAPI Validation, Schema Validation, Static Analysis, Security Scanning, Performance Benchmarks).

## Discovery
Searches for missing engineering knowledge. 
Discovery asks: *"What have we forgotten?"* (e.g., missing requirements, hidden assumptions, missing APIs, architectural opportunities).

## Spike
Some engineering questions require experimentation rather than reasoning. A Spike is a temporary, ephemeral implementation created solely to answer a specific engineering question.

Examples:
- Can this architecture scale?
- Can this library satisfy our latency requirements?
- Is this concurrency model practical?

Spike outputs include evidence, benchmark results, conclusions, and recommendations. Spike implementations are disposable; the knowledge produced becomes permanent.

---

# End-to-End Planning

AEOM plans products end-to-end rather than artifact-by-artifact.

    Vision
      ↓
    Product Overview
      ↓
    Product Brainstorming (Resolving ambiguity & feasibility)
      ↓
    Capability Planning
      ↓
    Architectural Brainstorming (Aligning technical preferences)
      ↓
    Architecture
      ↓
    Specifications
      ↓
    Contracts
      ↓
    Implementation Strategy

The objective is not documentation. The objective is reducing uncertainty.

---

# Progressive Planning

Planning is iterative and continues until remaining uncertainty becomes acceptable.

    Generate → Review → Gap Analysis → Discovery → Risk Analysis → Revise → Freeze

---

# Progressive Freezing

Engineering artifacts follow a common lifecycle:

    Draft → Review → Revise → Approved → Frozen → Implemented → Verified

Frozen artifacts represent agreed engineering knowledge. Changes require explicit governance.

---

# Review System (Specialized Persona Domains)

Review exists to discover problems while they are still inexpensive. Specialized reviewers examine engineering work strictly from their domains.

## Product Review
Focus: completeness, business value, user experience, acceptance criteria.

## Architecture Review
Focus: scalability, maintainability, modularity, dependency direction, abstraction quality.

## Quality Review
Focus: correctness, testability, regression risk, implementation quality.

## Security Review
Focus: authentication, authorization, attack surface, data protection. (Deterministic tooling should execute before reasoning).

## Performance Review
Focus: complexity, memory, latency, indexing, caching.

## UX Review
Focus: usability, accessibility, interaction consistency.

---

# Governance & Conflict Resolution

Governance applies engineering control proportional to risk. Routine engineering remains autonomous; high-risk engineering requires explicit approval.

**Low-risk changes (Auto-Approve):** documentation improvements, generated tests, logging, internal database indexes.
**High-risk changes (Hard Block):** public APIs, authentication, architecture, database schema changes.

When reviewers disagree (e.g., Performance vs. Security), the Harness creates a **Trade-off Record** documenting the conflicting recommendations, rationale, risks, and proposed resolution. Accepted trade-offs become permanent engineering knowledge.

---

# Validation & Engineering Evidence

Validation establishes engineering truth. Deterministic validation (unit tests, compiler checks, API validation, security scanners) always takes precedence over reasoning. 

Evidence is the foundation of engineering evolution. Engineering knowledge evolves through evidence (benchmark results, production telemetry, mid-implementation discoveries, spike results) rather than opinion.

---

# Continuous Improvement & Discoveries

Engineering is never complete. Every completed milestone feeds new knowledge back into the engineering process.

## Mid-Implementation Discoveries
Implementation is never isolated from planning. When an engineer or agent encounters an undocumented constraint or missing requirement during coding, the implementation loop pauses. A Discovery is logged, evaluated by Governance, and fed back upstream to update the Architecture or Spec before implementation resumes.

    Plan → Implement → Discover → Collect Evidence → Improve Knowledge → Continue

---

# Repository Organization

AEOM exists as an independent engineering platform, separated from individual projects.

    workspace/
    ├── aeom/                  (The Operating Model)
    │   ├── AEOM.md
    │   ├── templates/
    │   ├── schemas/
    │   ├── playbooks/
    │   └── scripts/
    │
    ├── project-a/             (The Implementation)
    │   ├── src/
    │   └── .aeom/             (Project-specific knowledge)
    │       ├── OVERVIEW.md
    │       ├── architecture/
    │       ├── contracts/
    │       └── discoveries/

AEOM teaches **how engineering is performed**. Projects define **what is being engineered**.

---

# Evolving AEOM

AEOM itself is expected to evolve. 

**Project Discoveries:** Improve the current project's engineering knowledge (e.g., missing requirements, improved architecture).
**AEOM Improvement Proposals:** Improve the global engineering methodology (e.g., better planning heuristics, stronger templates, new governance rules). Accepted proposals update the global `aeom/` repository, allowing future projects to automatically benefit.

---

# Human Responsibilities

Humans remain responsible for engineering judgement. Responsibilities include defining product vision, participating in brainstorming, approving major architectural changes, resolving significant trade-offs, and accepting releases. Routine engineering should increasingly become automated as organizational confidence grows.

---

# Long-Term Vision

AEOM establishes engineering as a continuously improving knowledge system. The ultimate objective is an engineering platform capable of accumulating institutional knowledge across projects, allowing every new product to begin with the collective engineering wisdom gained from every product that came before it. 

Engineering becomes a compounding asset. Software becomes the inevitable outcome of disciplined engineering knowledge.