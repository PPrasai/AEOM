---
artifact_id: ""            # e.g. "VIS-<project>-001"
artifact_type: vision
project: ""
version: 0.1.0
state: draft
risk_tier: high
depends_on: []
supersedes: null
owners: []                 # Vision is human-owned. The reasoning engine may structure, never invent.
---

# Vision — <Product Name>

> **MASTER MOLD — INSTRUCTIONS TO THE REASONING ENGINE**
> The Vision is the one artifact where ambiguity is *expected*. Do not resolve ambiguities here — your job is to surface them. On ingesting a Vision, enumerate every ambiguity into §4; the Harness routes them to the Brainstorming Q&A loop (see `harness/workflow_routing.json`).

## 1. The Change We Want in the World

One paragraph, written by or verbatim from the human owner.

## 2. Who It's For

## 3. What Success Looks Like (12–24 months)

## 4. Detected Ambiguities (populated by reasoning engine on ingest)

| ID | Ambiguity | Why it blocks planning | Routed to |
|---|---|---|---|

## 5. Review Log

| Date | Reviewer domain | Verdict | Issues raised (IDs) |
|---|---|---|---|
