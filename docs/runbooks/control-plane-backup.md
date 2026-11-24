# Control-plane backup runbook

## Create and verify

Run the default safe workflow from the project directory:

```powershell
./scripts/backup.ps1 CreateAndVerify
```

This creates a consistent online snapshot, copies it to the Dell, checks its SHA-256 manifest, restores it into an isolated temporary database, verifies SQLite integrity and table counts, and removes the temporary restore database.

Backups and manifests are stored outside the repository:

```text
%USERPROFILE%\.vajramesh\backups\control-plane
```

The directory ACL grants access only to the current Windows user. Each `.db` file has a matching `.db.json` manifest.

## Other commands

```powershell
./scripts/backup.ps1 List
./scripts/backup.ps1 VerifyLatest
./scripts/backup.ps1 Create
```

`Create` skips restore verification and should be reserved for troubleshooting. Prefer `CreateAndVerify` for routine use.

## Safety boundary

Restore verification never writes to `/data/vajramesh.db` or the Kubernetes PVC. It creates a random file under the local temporary directory and removes only that validated path afterward.

Do not commit, upload, or email backup databases. A live recovery must be performed only during an approved maintenance window with the control-plane deployment stopped; that destructive workflow is intentionally not automated yet.
