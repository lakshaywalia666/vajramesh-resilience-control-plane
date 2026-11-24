# ADR-0016: Start the developer platform with an evidence-backed service catalog

- Status: accepted
- Date: 2026-08-06

## Context

The original platform vision includes a portal, service catalog, scorecards,
and self-service templates. The running control plane already has the evidence
needed to make a catalog useful: topology, incidents, verified identities,
signed deployments, runbooks, and SLO measurements. Adding a separate frontend
stack or provisioning engine before joining these contracts would increase
resource cost without proving a developer workflow.

## Decision

VajraMesh 1.1.0 adds persistent, append-only service registrations to the
existing SQLite store and exposes them through the private control-plane API and
console. Scorecards deterministically join declared ownership, repository,
runbook, and SLO metadata with live topology, verified workload identity, and
signed supply-chain evidence.

Registration is explicitly metadata-only. It cannot create a repository,
database, namespace, deployment, cloud resource, credential, or privileged
session. Every registration is validated, audited, and included in the existing
backup and isolated restore-equivalence workflow.

## Consequences

Developers receive a real first portal workflow without a new service, database,
credential, or public ingress. Missing golden-path requirements become visible
instead of being silently fabricated. Repository generation and environment
provisioning remain later workflows and must use separate policy-gated state
machines rather than expanding catalog registration into an execution endpoint.
