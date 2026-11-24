# Reviewed recovery procedure

## Isolated backup verification

Restore verification uses a new temporary database and compares table counts with the live backup. The verification process never overwrites the live persistent volume.

## Approval boundary

Mutating recovery proposals require policy evaluation and explicit human approval before GitOps synchronization. Recovery is verified from health and service-level evidence after reconciliation.
