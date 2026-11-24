# ADR-0018: Persist digest-bound golden-path approval before creation

Status: accepted

Date: 2026-08-06

## Context

A deterministic preview is reviewable but does not prove that policy evaluated
the same bytes a person later approved. Approval also needs a finite lifetime,
replay protection, and durable audit evidence before an external creation
broker can safely be considered.

## Decision

VajraMesh 1.3.0 persists the complete immutable preview, its canonical manifest
SHA-256, request metadata, decision, reviewer, timestamps, status, and export
count in SQLite. Requests expire 24 hours after creation.

The state machine is `previewed -> awaiting_approval -> approved`. Policy may
instead transition `previewed -> denied`; the clock can transition any active
state to `expired`. Policy recomputes every file digest and byte count, rejects
unsafe paths, checks the canonical manifest, enforces the known template
version and security controls, reserves platform namespaces, and fails closed
when evidence is missing or malformed.

A named reviewer must submit the exact lowercase manifest SHA-256. Approval is
an atomic single-use transition, so a changed digest, expired request, invalid
state, or replay is rejected. Only an unexpired approved request can return an
approved export. The export contains the stored preview and has no filesystem,
GitHub, Kubernetes, DNS, database, cloud, or credential capability.

## Trust boundary

The reviewer name is an auditable assertion, not federated authentication. The
current gateway remains reachable only through authenticated Kubernetes
port-forward access. A future external creation broker must authenticate the
reviewer independently and use a narrowly scoped short-lived credential.

## Consequences

The platform now proves policy and human review against identical repository
bytes, survives backup and restore, expires stale authority, and prevents
approval replay. External creation remains intentionally absent until its own
authorization, recovery, and verification paths are implemented.
