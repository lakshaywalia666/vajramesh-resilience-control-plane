# ADR-0017: Preview golden paths before enabling external creation

Status: accepted

Date: 2026-08-06

## Context

The service catalog exposes missing operational controls, but developers still
need a repeatable starting point. Creating a GitHub repository or Kubernetes
environment is an external mutation with credential, cost, and authorization
implications. It must not be coupled directly to an unaudited form submission.

## Decision

VajraMesh 1.2.0 adds one deterministic `python-api` template. A validated
request returns a complete repository preview with content, byte length, a
SHA-256 for each file, and a canonical manifest SHA-256. The same request
always returns the same preview.

The template includes a dependency-free Python HTTP API, tests, pinned Python
base image, CI, trace-correlated structured request telemetry, non-root
container, Kubernetes probes, resource limits,
read-only root filesystem, dropped capabilities, private ClusterIP service,
bounded network policy, security guidance, and catalog metadata.

Preview creation records only bounded metadata in the audit log. The response
declares `action_capability: false`, has no execution endpoint, and explicitly
states that policy evaluation and human approval are required before external
creation can be implemented.

## Approval contract

Future external creation must use an explicit state machine:

1. `previewed`: immutable template and manifest digest selected.
2. `policy_approved`: repository visibility, owner, namespace, quota, and
   allowed template version evaluated fail-closed.
3. `human_approved`: an authenticated reviewer approves the exact digest.
4. `creating`: a narrowly scoped broker uses a short-lived credential.
5. `verified` or `failed`: repository protections and environment health are
   independently checked and audited.

No state may be skipped. Changing input or the manifest digest invalidates all
prior approvals. Version 1.2.0 implements only `previewed`.

## Consequences

Developers can inspect and test a complete standard without granting VajraMesh
repository or cloud credentials. The next implementation can focus on the
policy and approval states without changing the preview contract. Automatic
repository, namespace, database, DNS, and cloud-resource creation remain out of
scope until those transitions have tests and a recovery procedure.
