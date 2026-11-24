# M4 digital-twin and blast-radius evaluation runbook

## Scope

This runbook verifies the local persisted topology, deterministic blast-radius
baseline, and one controlled prediction-versus-observation experiment. It does
not create a second cluster, contact a cloud provider, or treat a graph
traversal as an AI prediction.

## Deploy

Create and verify a control-plane backup before changing the image:

```powershell
./scripts/backup.ps1 CreateAndVerify
./scripts/image.ps1 BuildAndLoad
./scripts/cluster.ps1 DeployControlPlane
```

## Observe the lab topology and query impact

```powershell
./scripts/cluster.ps1 TestDigitalTwin
```

The test records the gateway cluster, first-party services, control-plane
SQLite store, and checkout journey. It then models failure propagation using
explicit edge directions and checks the two-hop impact of losing the gateway
cluster.

The API endpoints are:

- `POST /api/v1/topology` to transactionally upsert observed nodes and edges;
- `GET /api/v1/topology` to read the current graph; and
- `GET /api/v1/topology/blast-radius?node_id=...&max_depth=...` to return
  deterministic shortest impact paths;
- `POST /api/v1/topology/evaluations` to have the server recompute a prediction
  and persist its comparison with observed affected nodes; and
- `GET /api/v1/topology/evaluations` to list immutable evaluation evidence.

`max_depth` must be between 1 and 8. Older observations never overwrite newer
topology. Edges referencing unknown nodes reject the complete transaction.

## Run the bounded payment outage

```powershell
./scripts/cluster.ps1 TestBlastRadiusExperiment
./scripts/cluster.ps1 TestHealthySlo
```

The experiment first refreshes the topology, verifies that a payment-service
outage predicts only `journey:checkout`, records the payment deployment's
original replica count, and scales it to zero. It requires both zero ready
replicas and zero ready EndpointSlice endpoints before submitting the observed
checkout impact. The server persists Jaccard accuracy, precision, recall, F1,
exact match, and mismatch sets.

The original replica count is restored in a `finally` cleanup path and rollout
recovery must succeed before the command returns. If the command reports a
critical restoration failure, stop further experiments and recover the
payment deployment directly from its reviewed manifest.

## Deploy and measure the second logical cluster

The `vajraedge` namespace is a resource-capped logical failure domain on the
same physical gateway. It does not provide hardware or site redundancy.

```powershell
./scripts/cluster.ps1 DeployEdgeCluster
./scripts/cluster.ps1 TestMultiClusterExperiment
```

The deployment adds one digest-pinned heartbeat with no service-account token,
no public ingress, a 5m CPU / 16 MiB request, and a default-deny network
boundary. The experiment predicts from `cluster:edge-lab`, requires only the
edge heartbeat service and `journey:edge-checkout` in the affected set, scales
the heartbeat to zero, persists the comparison, and restores one ready replica
before returning.

Inspect the logical-cluster budget and recovery:

```powershell
kubectl --kubeconfig "$env:USERPROFILE\.vajramesh\kubeconfigs\gateway.yaml" `
  -n vajraedge get resourcequota,limitrange,networkpolicy,deployment,pod,endpointslice
```

## Verification boundary

This result remains a deterministic baseline. Do not present it as learned
causal inference or physical failover. Move to a second machine or short-lived
cloud agent only after both local experiments are repeatable and their
persisted evidence restores correctly from backup.
