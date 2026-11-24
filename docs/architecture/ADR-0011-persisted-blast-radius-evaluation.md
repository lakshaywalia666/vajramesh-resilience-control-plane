# ADR-0011: Persisted blast-radius evaluation

## Status

Accepted

## Context

A deterministic topology traversal is useful only if its predictions can be
compared with controlled observations. Sending a caller-supplied prediction
would weaken the evidence because a test client could submit the answer it
expects. The first experiment must also remain inside VajraRange and must not
leave the payment workload unavailable after an error.

## Decision

1. The API accepts a scenario, root node, bounded traversal depth, observed
   affected-node IDs, and an observation timestamp. It does not accept a
   caller-computed prediction.
2. The control plane recomputes the predicted set from the current persisted
   graph while holding the store's serialization boundary.
3. Every observed ID must already exist in the graph. Unknown IDs, duplicate
   IDs, the root in the affected set, and malformed timestamps fail closed
   without creating an evaluation or audit record.
4. Each evaluation is an immutable row containing predicted and observed sets,
   true positives, false positives, false negatives, Jaccard accuracy,
   precision, recall, F1, exact-match status, and timestamps.
5. The controlled payment experiment scales only the isolated VajraRange
   deployment to zero, confirms zero ready replicas and zero ready service
   endpoints, records checkout as observed impact, and restores the original
   replica count in a `finally` cleanup path.
6. SQLite online backup and isolated restore verification include evaluation
   rows under the existing backup procedure.

## Consequences

- A measurement can be reproduced and audited without adding a database,
  service, cloud resource, credential, or GPU dependency.
- Jaccard accuracy measures set overlap; precision and recall keep over- and
  under-prediction visible instead of hiding them behind one score.
- The observation is a bounded availability experiment, not learned causal
  inference and not autonomous remediation.
- Later multi-cluster experiments can use the same contract and metrics while
  adding richer observation sources.
