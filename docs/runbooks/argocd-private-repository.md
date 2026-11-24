# Argo CD private repository runbook

## Security boundary

Argo CD receives one repository-scoped, read-only SSH deploy key. The private key belongs under `%USERPROFILE%\.vajramesh\credentials`, is never committed, and is copied only into the `argocd/repo-vajramesh-resilience-control-plane` Kubernetes Secret. No GitHub personal access token is required.

## Install and register

Add a dedicated read-only SSH deploy key in the new GitHub repository's settings.
Save its private key as `%USERPROFILE%\.vajramesh\credentials\github-vajramesh-resilience-control-plane-deploy` or pass its path with `-PrivateKeyPath`.

```powershell
./scripts/gitops.ps1 Validate
./scripts/gitops.ps1 InstallCore
./scripts/gitops.ps1 RegisterRepository
```

`InstallCore` sets a bounded five-minute repository-render timeout. This is
needed for the hardened SPIRE chart on the gateway's constrained connection;
it does not enable retries without limit or automated synchronization.

After the chart and Argo manifests are merged to `main`, create the manual-sync application:

```powershell
./scripts/gitops.ps1 ApplyApplication
./scripts/gitops.ps1 Status
```

## Approval and synchronization

1. The remediation service returns `requires_approval`; it never runs Git or Kubernetes commands.
2. A human reviews and approves the evidence-linked remediation.
3. A dedicated branch changes only the declared Helm value or manifest needed for recovery.
4. CI validates Python, Rego, Helm rendering, and Kubernetes object structure.
5. A human reviews and merges the pull request.
6. A human initiates Argo CD synchronization and then runs health/SLO verification.

Argo CD automated sync is intentionally absent. Deleting the repository Secret immediately removes its Git access without changing GitHub account credentials.

## GitOps proposal policy

Every GitOps proposal remains evidence-linked and `requires_approval`. Retrieved
runbook text is reference material rather than trusted policy. Only the tested
OPA decision and the authenticated human review authorize the narrowly scoped
branch before CI, merge, and manual synchronization.

## Controlled rollback drill

After an unavailable-image drill has been manually synchronized and the existing replica is confirmed healthy, create the evidence-linked proposal:

```powershell
./scripts/rollback-drill.ps1 Propose
```

Use the returned `gitopsBranch` for the rollback pull request. After CI, review, merge, manual Argo CD synchronization, and health/SLO checks, close the audit loop with:

```powershell
./scripts/rollback-drill.ps1 Verify -RemediationId <remediation-id>
```
