# Delivery roadmap

## M0 — executable incident spine (complete)

- Canonical event ingestion
- Correlation into incidents
- Deterministic, explainable root-cause ranking
- Action allowlist and risk classification
- Mandatory approval for mutating actions
- Simulated GitOps proposal and immutable-style audit trail
- Recovery verification

Exit achieved: local/API tests pass and the K3s-deployed API demo produces a verified incident.

## M1 — observable demo workload (current)

- Payment API and PostgreSQL demo
- OpenTelemetry traces and metrics
- OTel Collector, Prometheus, Grafana, Loki, and Tempo in an on-demand profile
- Real deployment and SLO events entering the M0 contract

Current increment achieved: the payment workload emits standard OTLP traces and raw metrics through a private Collector and narrow canonical adapter. A pure evaluator suppresses healthy measurements and turns measured latency and error-rate violations into evidence. A controlled bad release creates two span events and two evaluated metric events, then completes the M0 remediation path.

Exit achieved: a controlled bad release creates one evidence-linked incident and reaches verified remediation.

Operational hardening achieved: the SQLite control-plane state has a consistent online backup, external copy, SHA-256 manifest, and isolated restore-equivalence test.

## M2 — local GitOps and policy

- K3s management cluster on the gateway
- Argo CD, Helm, and a real Git repository workflow
- OPA policy adapter and Kubernetes server-side dry run
- Rollback PR followed by health/SLO verification

Completed increment: the Helm chart, digest-pinned OPA service, fail-closed adapter, manual-sync Argo CD Core application, and server-side validation path are live. A controlled unavailable-image release retained the healthy replica, generated an evidence-linked OPA-approved remediation, and recovered through a separate reviewed rollback PR.

Exit achieved: the drill completed policy, approval, Git review, manual reconciliation, health/SLO verification, and the final audit transition without a service interruption.

## M3 — security identity path

- SPIRE workload identity
- Falco plus one focused eBPF sensor prototype
- Image/SBOM/signature evidence
- Isolated VajraRange scenario

Exit: identity and runtime evidence change the root-cause ranking.

Working increments achieved: SPIRE issues scoped service-account identities, the payment workload verifies its own SVID, and one Falco modern-eBPF rule observes a fake credential read in VajraRange. A read-only adapter verifies the pod UID and service account against Kubernetes before identity-linked evidence receives a bounded ranking bonus. All four first-party runtime images carry their source revisions and have Syft SPDX SBOMs bound to their Docker and live K3s digests by Cosign-signed offline evidence envelopes. The local evidence path is complete; measure and consolidate it before considering registry admission.

## M4 — multi-cluster and digital twin

- Second local logical cluster
- Graph ingestion and temporal relationships
- Blast-radius queries and prediction baseline
- Short-lived AWS/GCP agents only after local success

Exit achieved locally: loss of the simulated edge cluster produced a correctly predicted and measured blast radius.

Current increment achieved: control plane `0.8.0` retains the M4 topology contract and data. The live graph contains ten nodes and ten edges across `gateway-lab` and the quota-limited `edge-lab` logical identity. Both bounded outage experiments reached zero ready endpoints, produced exact predicted and observed impact with all scores at `1.0`, restored their original replicas, and survived verified backup/restore. This proves the local contract and evaluation baseline, not physical high availability or cloud failover.

## M5 — evaluated AI assistance

- Runbook retrieval
- LLM explanation behind the action gateway
- Prompt-injection and poisoned-document tests
- MLflow evaluation and deterministic fallback
- Optional two-hour L4 experiment with a written benchmark

Exit achieved locally: the evaluated assistance path produces faithful cited explanations, excludes poisoned instructions, and cannot execute tools directly.

Current increment achieved: control plane `1.0.0` indexes 38 sections from seven reviewed local runbooks and serves a read-only operator console from the same private service. Ten versioned relevance, paraphrase, and prompt-injection cases score retrieval recall at three, citation coverage, explanation source coverage, extractive faithfulness, and safety at `1.0`, with mean reciprocal rank `0.95`. Two additional poisoned-document cases require the hostile document to be retrieved, detected, and excluded while retaining a safe cited claim; all poison metrics are `1.0`. Raw queries remain excluded from server logs and audit records. The deterministic baseline satisfies the current suite, so no model, vector store, GPU, cloud resource, credential, or frontend service was added.

## M6 — internal developer platform

- Persistent service catalog and ownership
- Evidence-backed readiness scorecards
- Golden-path repository templates
- Policy-gated environment and database requests
- Temporary privileged-access workflow

Current increment achieved: control plane `1.3.0` accepts bounded metadata-only service registrations and generates a complete 14-file Python API repository through the private API and portal. Seven scorecard checks join ownership, repository, reviewed runbook, SLO, digital-twin, verified workload-identity, and signed-deployment evidence. Golden-path requests persist the immutable files and canonical digest for 24 hours. A fail-closed policy recomputes file and manifest integrity, enforces template and workload controls, and reserves platform namespaces. A named human approval is bound atomically to the exact digest, cannot be replayed, and gates a read-only approved export. Every transition is audited and covered by backup/restore tests.

Next exit: implement policy-gated environment requests and temporary privileged-access requests without standing credentials. Keep the external creation broker absent until authenticated authorization, least-privilege credentials, cleanup, and independent verification have test coverage.
