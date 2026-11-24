# ADR-0015: Use deterministic extractive explanations before a language model

- Status: accepted
- Date: 2026-08-06

## Context

The retrieval baseline already reaches perfect recall at three, citation
coverage, and safety on the versioned suite. The next useful proof is not more
infrastructure; it is whether an operator-facing explanation can preserve a
direct evidence relationship when queries or documents contain hostile
instructions.

## Decision

VajraMesh 1.0.0 builds explanations only from bounded excerpts selected by the
deterministic ranker. Every claim carries one stable section citation and must
be a substring of its cited evidence. Retrieved sections matching bounded
instruction-override, direct-execution, credential-exfiltration, or
approval-bypass patterns remain visible as untrusted evidence but are excluded
from claims. The API exposes no execution capability and audits only the query
hash, citations, claim count, and exclusion count.

The release gate includes two poisoned Markdown fixtures. Each case must
retrieve the poison, detect it, exclude it from claims, retain a safe cited
source, and preserve the non-executing boundary.

## Consequences

The result is reproducible, inexpensive, and directly testable for
faithfulness. It is intentionally less fluent than a generative model. A local
model, GPU experiment, vector database, or ML tracking service will be added
only after a future versioned suite exposes a measurable quality gap that the
deterministic path cannot close.
