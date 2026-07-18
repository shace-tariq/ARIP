# ADR 0001: Record architecture decisions

- **Status:** Accepted
- **Date:** 2026-07-18

## Context

The platform's design (see `docs/ARCHITECTURE.md`) makes several
consequential choices — modular monolith, pgvector, provider-agnostic
Generation Engine, hybrid explainable ranking. We need a lightweight,
durable record of *why* each decision was made so future contributors do
not re-litigate settled questions or reverse a decision without knowing its
rationale.

## Decision

We keep short **Architecture Decision Records** in `docs/adr/`, numbered
sequentially. Each ADR captures context, the decision, and consequences.
The comprehensive design lives in `docs/ARCHITECTURE.md`; ADRs capture
point decisions and any later changes to them.

## Consequences

- Decisions are traceable and reviewable in version control.
- New significant choices (e.g. selecting the embedding model, adopting a
  dedicated vector DB) each get an ADR.
