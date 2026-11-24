# ADR-0006: Verify online SQLite backups outside the cluster

- Status: accepted
- Date: 2026-08-06

## Context

The control plane persists incidents, evidence, remediations, and audit records on a local-path PVC. Copying an active SQLite file directly can produce an inconsistent snapshot, while restoring over the live database during routine testing would risk the working system.

## Decision

- Use SQLite's online backup API while the control plane remains available.
- Copy snapshots from the pod into `%USERPROFILE%\.vajramesh\backups\control-plane`, outside the repository and cluster disk.
- Restrict the local backup directory ACL to the current Windows user.
- Write a JSON manifest containing the source, size, SQLite table counts, and SHA-256 digest.
- Verify the manifest digest before every restore test.
- Restore into a new randomly named database under the local temporary directory.
- Run SQLite integrity checks and compare every application table count between the backup and restored database.
- Remove the isolated restore target after verification and remove the in-pod temporary snapshot after transfer.
- Never overwrite the live PVC or automatically delete retained backups.

## Consequences

- Backups are transactionally consistent even while requests continue.
- A successful test proves both snapshot integrity and the ability to reconstruct an equivalent database.
- Loss of the gateway disk does not destroy the local backup copy stored on the Dell.
- Backup contents include operational evidence and must remain private; they are ignored by Git and stored under a user-only ACL.
- A deliberate live recovery procedure remains a separate, approval-gated operation.
