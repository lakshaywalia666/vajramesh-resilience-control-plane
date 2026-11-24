# M3 workload identity and runtime-evidence runbook

## Scope

This runbook deploys SPIRE, one Falco rule, the verification adapter, and a fake credential probe on the gateway. The exercise is confined to `vajrarange`; the decoy value is not a credential.

Pinned inputs:

- SPIRE CRDs chart `0.6.0`
- SPIRE chart `0.30.0` (SPIRE `1.15.2`)
- Falco chart `9.1.0` (Falco `0.44.1`)
- modern eBPF driver on the gateway's Linux `7.0` kernel

Chart versions and rendered container digests are recorded in `infrastructure/security/`.

## Preconditions

1. Gateway kubeconfig exists at `%USERPROFILE%\.vajramesh\kubeconfigs\gateway.yaml`.
2. The three locally built images are loaded into K3s:

   ```powershell
   ./scripts/image.ps1 BuildAndLoad
   ./scripts/image.ps1 BuildAndLoadPayment
   ./scripts/image.ps1 BuildAndLoadFalcoAdapter
   ```

3. The node has at least 1 GiB available memory. Do not deploy Falco to a paid cloud host for this scenario.

## Deployment order

Apply the namespace budgets first, then SPIRE CRDs, SPIRE, the application workloads, and finally Falco. This ensures CSI exists before the identity-enabled pods are rolled out and the Falco receiver exists before HTTP output starts.

```powershell
$kubeconfig = Join-Path $env:USERPROFILE '.vajramesh\kubeconfigs\gateway.yaml'
$helm = Join-Path $env:USERPROFILE '.vajramesh\tools\helm\4.2.0\windows-amd64\helm.exe'

kubectl --kubeconfig $kubeconfig apply -f infrastructure/kubernetes/base/namespaces.yaml
& $helm template spire-crds spiffe/spire-crds --version 0.6.0 --namespace spire-server |
  kubectl --kubeconfig $kubeconfig apply --server-side -f -
& $helm template spire spiffe/spire --version 0.30.0 --namespace spire-server --skip-tests `
  --values infrastructure/security/spire-values.yaml |
  kubectl --kubeconfig $kubeconfig apply --server-side -f -

kubectl --kubeconfig $kubeconfig rollout status statefulset/spire-server -n spire-server --timeout=300s
kubectl --kubeconfig $kubeconfig rollout status daemonset/spire-agent -n spire-system --timeout=300s
kubectl --kubeconfig $kubeconfig rollout status daemonset/spire-spiffe-csi-driver -n spire-system --timeout=300s

./scripts/cluster.ps1 DeployControlPlane
kubectl --kubeconfig $kubeconfig apply -f infrastructure/kubernetes/apps/runtime-security/deployment.yaml
./scripts/cluster.ps1 DeployPayment

& $helm template falco falcosecurity/falco --version 9.1.0 --namespace falco `
  --values infrastructure/security/falco-values.yaml |
  kubectl --kubeconfig $kubeconfig apply --server-side -f -
kubectl --kubeconfig $kubeconfig rollout status daemonset/falco -n falco --timeout=300s
```

## Verify identity

Port-forward the payment service and request `/identity`. The response must be HTTP 200 and must contain:

```json
{
  "identity": "spiffe://vajramesh.local/ns/vajrarange/sa/payment-service",
  "verified": true,
  "credential_exposed": false
}
```

If the endpoint returns 503, inspect the CSI and agent pods before changing the application:

```powershell
kubectl --kubeconfig $kubeconfig get pods -n spire-system
kubectl --kubeconfig $kubeconfig logs -n spire-system daemonset/spire-agent -c spire-agent --tail=100
```

## Run the bounded evidence drill

Record the current incidents, then perform exactly one read of the decoy file:

```powershell
$probe = kubectl --kubeconfig $kubeconfig get pod -n vajrarange `
  -l app.kubernetes.io/name=runtime-probe -o jsonpath='{.items[0].metadata.name}'
kubectl --kubeconfig $kubeconfig exec -n vajrarange $probe -- `
  cat /var/run/vajrarange/decoy/credential
```

The printed value must begin with `VAJRAMESH_DECOY`. Within several seconds, the control plane should contain a new high-severity incident whose event has:

- `source: falco`
- `event_type: security.secret_access`
- `workload_identity: spiffe://vajramesh.local/ns/vajrarange/sa/runtime-probe`
- `attributes.identity_verified: true`
- `attributes.identity_verifier: kubernetes-api`
- a top-cause score of `0.99`

Never change this runbook to read `/etc/shadow`, Kubernetes secrets, or user data.

## GitOps handoff

After review and merge, apply both projects and all applications. Synchronization stays manual.

```powershell
kubectl --kubeconfig $kubeconfig apply -f infrastructure/argocd/projects
kubectl --kubeconfig $kubeconfig apply -f infrastructure/argocd/applications
```

Sync in this order: `vajramesh-workloads`, `spire-crds`, `spire`, `falco`, then
`vajramesh-control-plane`. Confirm each application is `Synced` and `Healthy`
before continuing.

## Rollback

Delete only the bounded runtime components first:

```powershell
kubectl --kubeconfig $kubeconfig delete -f infrastructure/kubernetes/apps/runtime-security/deployment.yaml
& $helm template falco falcosecurity/falco --version 9.1.0 --namespace falco `
  --values infrastructure/security/falco-values.yaml |
  kubectl --kubeconfig $kubeconfig delete -f -
```

Do not delete SPIRE while any pod still references `csi.spiffe.io`; restore the prior payment deployment first. PVC deletion is intentionally excluded so SPIRE state is recoverable.
