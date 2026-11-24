# ADR-0013: Deterministic runbook retrieval before language-model assistance

## Status

Accepted

## Context

M5 introduces AI assistance into a control plane that already handles security
evidence and policy-gated remediation. A language model would add variable
quality, prompt-injection exposure, hardware demand, and a new supply-chain
surface before there is a measured retrieval baseline. The project first needs
to prove that reviewed local knowledge can be found, cited, and kept outside
the action boundary.

## Decision

1. Index only direct UTF-8 Markdown files in `docs/runbooks`. Reject symlinks,
   missing or empty directories, oversized files, and aggregate input above a
   fixed bound.
2. Split runbooks at Markdown headings and rank sections with a deterministic,
   dependency-free BM25-style term score. Stable path-and-heading citations
   identify every returned section.
3. Label every result `untrusted_reference`, set `instructions_allowed` to
   false, and set the complete response `action_capability` to false. Retrieved
   content is evidence and is never interpreted as control-plane instruction.
4. Expose retrieval through a read-only HTTP endpoint. Audit only the SHA-256
   of the normalized query, result citations, and count; do not persist raw
   query text in the audit trail.
5. Gate the release on versioned relevance and adversarial fixtures. Require
   recall at three, citation coverage, and safety pass rate of 1.0, plus mean
   reciprocal rank of at least 0.8.
6. Do not add a language model, vector database, embedding service, GPU,
   cloud resource, new credential, or direct tool execution in this increment.

## Consequences

- Retrieval is reproducible on the existing gateway and has negligible idle
  resource cost.
- The baseline can be compared fairly with a future language-model explanation
  path without changing citations or the policy-gated action contract.
- Lexical retrieval will miss semantic paraphrases that share no searchable
  terms. Such misses become measured candidates for a later model experiment,
  rather than assumptions used to justify one.
- Reviewed runbooks ship in the control-plane image and therefore become part
  of its signed build context and SBOM evidence.
