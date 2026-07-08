# Institutional Knowledge Index

36 settled artifacts across the workspace. Regenerate with `python aeom/scripts/build_knowledge_index.py` (do not edit by hand).

## Spike Report

| ID | Project | State | Tier | Title | Path |
|---|---|---|---|---|---|
| SPK-gov-graph-001 | gov-graph | frozen | low | Spike Report — CORS support of SubSquare/Subscan | `gov-graph/.aeom/spikes/SPK-gov-graph-001.md` |
| SPK-gov-graph-002 | gov-graph | frozen | low | Spike Report — Resolving DIS-gov-graph-003 (real endpoint failures) | `gov-graph/.aeom/spikes/SPK-gov-graph-002.md` |
| SPK-opengov-atlas-001 | opengov-atlas | frozen | low | Spike Report — Executed proof-of-feasibility: Subsquid indexer downloads real OpenGov data | `opengov-atlas/.aeom/spikes/SPK-opengov-atlas-001.md` |
| SPK-opengov-atlas-002 | opengov-atlas | frozen | low | Spike Report — Local SQLite single-hop latency & per-row size (serving-model evidence) | `opengov-atlas/.aeom/spikes/SPK-opengov-atlas-002.md` |
| SPK-opengov-atlas-003 | opengov-atlas | frozen | medium | Spike Report — Relay pre-migration decode, full-history census, DB-size, and graph-closure proof | `opengov-atlas/.aeom/spikes/SPK-opengov-atlas-003.md` |

## Discovery

| ID | Project | State | Tier | Title | Path |
|---|---|---|---|---|---|
| DIS-gov-graph-001 | gov-graph | frozen | low | Discovery — Implementation sandbox has no real browser context to execute the CORS spike | `gov-graph/.aeom/discoveries/DIS-gov-graph-001.md` |
| DIS-gov-graph-002 | gov-graph | frozen | low | Discovery — No live SubSquare response could be captured in this sandbox; Adapter built and tested against a reconstructed fixture instead | `gov-graph/.aeom/discoveries/DIS-gov-graph-002.md` |
| DIS-gov-graph-003 | gov-graph | frozen | medium | Discovery — The SubSquare list-endpoint paths used by the Data Layer are wrong (confirmed in a real browser) | `gov-graph/.aeom/discoveries/DIS-gov-graph-003.md` |
| DIS-gov-graph-004 | gov-graph | frozen | medium | Discovery — SPK-gov-graph-002's "headers fix" claim was undersupported; Subscan requires an API key, pivoting to Subscan-primary | `gov-graph/.aeom/discoveries/DIS-gov-graph-004.md` |
| DIS-gov-graph-005 | gov-graph | frozen | medium | Discovery — Real authenticated Subscan responses correct two guessed fields; data is heterogeneous | `gov-graph/.aeom/discoveries/DIS-gov-graph-005.md` |
| DIS-gov-graph-006 | gov-graph | frozen | medium | Discovery — Per-item adaptation was too strict: an unrecognized state name silently dropped valid referenda, producing an unexplained blank canvas | `gov-graph/.aeom/discoveries/DIS-gov-graph-006.md` |
| DIS-gov-graph-007 | gov-graph | frozen | medium | Discovery — Confirmed real Subscan referenda shape; DIS-gov-graph-005's "heterogeneous pre-OpenGov data" theory was wrong | `gov-graph/.aeom/discoveries/DIS-gov-graph-007.md` |
| DIS-gov-graph-009 | gov-graph | frozen | medium | Discovery — Side Panel handled only Referendum nodes; account footprint used an invented endpoint; a Zustand selector caused an infinite render loop | `gov-graph/.aeom/discoveries/DIS-gov-graph-009.md` |
| DIS-gov-graph-010 | gov-graph | frozen | medium | Discovery — Free-tier Subscan rate limiting caused all-or-nothing account-footprint failures | `gov-graph/.aeom/discoveries/DIS-gov-graph-010.md` |
| DIS-gov-graph-011 | gov-graph | frozen | medium | Discovery — Developer Mode under-delivered on source vision §4.4; real call-argument decoding added | `gov-graph/.aeom/discoveries/DIS-gov-graph-011.md` |
| DIS-gov-graph-012 | gov-graph | frozen | medium | Discovery — Subscan's free tier gates `/referenda/delegates`; votes/delegations moved to direct on-chain RPC queries | `gov-graph/.aeom/discoveries/DIS-gov-graph-012.md` |
| DIS-gov-graph-013 | gov-graph | frozen | medium | Discovery — Polkadot's Relay Chain no longer holds governance storage; on-chain integration was silently reading empty state | `gov-graph/.aeom/discoveries/DIS-gov-graph-013.md` |
| DIS-gov-graph-014 | gov-graph | frozen | medium | Discovery — Subscan's account-filtered referendums endpoint (used for "proposed referenda") also 403s consistently; moved on-chain | `gov-graph/.aeom/discoveries/DIS-gov-graph-014.md` |
| DIS-gov-graph-015 | gov-graph | frozen | medium | Discovery — Influence-trace drill-down cluster renders with no edge back to the node the user clicked | `gov-graph/.aeom/discoveries/DIS-gov-graph-015.md` |
| DIS-gov-graph-016 | gov-graph | frozen | medium | Discovery — Clicking a Vote/Delegation/Proposal node wiped its own Account cluster off the canvas | `gov-graph/.aeom/discoveries/DIS-gov-graph-016.md` |
| DIS-opengov-atlas-001 | opengov-atlas | frozen | high | Discovery — Relay-era OpenGov cross-runtime deltas (vote source, delegation shape) + measured DB-size inputs | `opengov-atlas/.aeom/discoveries/DIS-opengov-atlas-001.md` |
| DIS-opengov-atlas-002 | opengov-atlas | frozen | high | Discovery — Real measured DB size (supersedes projection), vote de-duplication requirement, and measured graph completeness | `opengov-atlas/.aeom/discoveries/DIS-opengov-atlas-002.md` |

## Feasibility Matrix

| ID | Project | State | Tier | Title | Path |
|---|---|---|---|---|---|
| FM-gov-graph-001 | gov-graph | frozen | high | Feasibility Matrix — Polkadot GovGraph MVP | `gov-graph/.aeom/FM-gov-graph-001.md` |
| FM-opengov-atlas-001 | opengov-atlas | frozen | high | Feasibility Matrix — OpenGov Atlas | `opengov-atlas/.aeom/FM-opengov-atlas-001.md` |

## Architecture Spec

| ID | Project | State | Tier | Title | Path |
|---|---|---|---|---|---|
| AS-gov-graph-001 | gov-graph | implemented | high | Architecture Specification — Polkadot GovGraph MVP | `gov-graph/.aeom/AS-gov-graph-001.md` |
| AS-opengov-atlas-001 | opengov-atlas | frozen | high | Architecture Specification — OpenGov Atlas | `opengov-atlas/.aeom/AS-opengov-atlas-001.md` |

## Specification

| ID | Project | State | Tier | Title | Path |
|---|---|---|---|---|---|
| SPEC-gov-graph-001 | gov-graph | implemented | medium | Specification — Implementation Strategy | `gov-graph/.aeom/SPEC-gov-graph-001.md` |
| SPEC-opengov-atlas-001 | opengov-atlas | frozen | medium | Specification — Implementation Strategy | `opengov-atlas/.aeom/SPEC-opengov-atlas-001.md` |

## Contract

| ID | Project | State | Tier | Title | Path |
|---|---|---|---|---|---|
| CON-gov-graph-001 | gov-graph | implemented | medium | Contract — SubSquare/Subscan Data Adapter | `gov-graph/.aeom/contracts/CON-gov-graph-001.md` |
| CON-gov-graph-002 | gov-graph | verified | high | Contract — Internal Graph Node/Edge Model | `gov-graph/.aeom/contracts/CON-gov-graph-002.md` |
| CON-gov-graph-003 | gov-graph | verified | medium | Contract — Zustand Store | `gov-graph/.aeom/contracts/CON-gov-graph-003.md` |
| CON-gov-graph-004 | gov-graph | implemented | medium | Contract — Serverless Proxy Passthrough (Conditional) | `gov-graph/.aeom/contracts/CON-gov-graph-004.md` |
| CON-opengov-atlas-001 | opengov-atlas | frozen | high | Contract — SQLite Schema, Typed Edge Model & Data Access Layer API | `opengov-atlas/.aeom/contracts/CON-opengov-atlas-001.md` |
| CON-opengov-atlas-002 | opengov-atlas | frozen | high | Contract — Backfill Decode Mapping (archive JSON → store rows) | `opengov-atlas/.aeom/contracts/CON-opengov-atlas-002.md` |

## Product Overview

| ID | Project | State | Tier | Title | Path |
|---|---|---|---|---|---|
| PO-gov-graph-001 | gov-graph | frozen | high | Product Overview — Polkadot GovGraph MVP | `gov-graph/.aeom/PO-gov-graph-001.md` |
| PO-opengov-atlas-001 | opengov-atlas | frozen | high | Product Overview — OpenGov Atlas | `opengov-atlas/.aeom/PO-opengov-atlas-001.md` |
