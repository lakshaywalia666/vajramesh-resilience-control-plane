<div align="center">

# ⚡ VajraMesh

### Autonomous resilience, security evidence, GitOps control, and safe developer workflows—built for a resource-constrained multi-cloud lab

[![Release](https://img.shields.io/badge/release-1.3.0-f6b93b?style=for-the-badge)](docs/STATUS.md)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)](pyproject.toml)
[![Kubernetes](https://img.shields.io/badge/K3s-v1.36.2-326CE5?style=for-the-badge&logo=kubernetes&logoColor=white)](infrastructure/)
[![GitOps](https://img.shields.io/badge/Argo_CD-Synced_%2F_Healthy-EF7B4D?style=for-the-badge&logo=argo&logoColor=white)](docs/runbooks/argocd-private-repository.md)
[![Security](https://img.shields.io/badge/Supply_Chain-Signed-18a999?style=for-the-badge&logo=sigstore&logoColor=white)](evidence/supply-chain/)
[![Tests](https://img.shields.io/badge/tests-58_passing-2ea44f?style=for-the-badge)](tests/)

**Local-first · ₹0 default spend · Policy-gated · Human-approved · Evidence-backed**

[Why VajraMesh?](#-why-vajramesh) · [Architecture](#-system-architecture) · [Use it](#-how-to-use-vajramesh) · [Security](#-security-and-trust-boundaries) · [Evidence](#-verified-live-evidence) · [Roadmap](#-scope-and-roadmap)

</div>

---

## 🎯 What is VajraMesh?

VajraMesh is a working research platform for operating resilient and secure services across constrained infrastructure. It turns telemetry and runtime-security signals into correlated incidents, ranks likely causes, evaluates proposed remediation through policy, requires human approval, records a GitOps proposal, and verifies recovery.

It also provides an internal developer-platform path: service registration, evidence-backed readiness scorecards, cited operational guidance, and a deterministic Python API golden path whose exact file digest must pass policy and human review before export.

VajraMesh is deliberately honest about its boundaries. The current release is a validated local gateway deployment with two logical cluster identities. It does **not** claim physical high availability, automatic cloud failover, or unconstrained autonomous execution.

> The core rule: recommendation is not authorization. No AI or retrieved document can directly run a shell command, mutate Kubernetes, or bypass policy and human approval.

## ⚙️ 60-second local start

Requirements: Access to this private GitHub repository, Git, and Docker Desktop or Docker Engine with Compose v2.

```bash
git clone https://github.com/lakshaywalia666/vajramesh-resilience-control-plane.git
cd vajramesh-resilience-control-plane
./scripts/local.sh start
```

Windows PowerShell:

```powershell
git clone https://github.com/lakshaywalia666/vajramesh-resilience-control-plane.git
Set-Location vajramesh-resilience-control-plane
./scripts/local.ps1 Start
```

Open `http://127.0.0.1:8080/`. The launcher builds the current source, starts OPA and the control plane, waits for both health checks, and keeps all access bound to localhost. Use `./scripts/local.sh stop` or `./scripts/local.ps1 Stop` to stop it without deleting persisted data.

## 🔄 How the tool works

1. **Observe:** canonical telemetry and runtime-security events enter the control plane.
2. **Correlate:** related evidence becomes an incident with ranked, evidence-linked root-cause hypotheses.
3. **Constrain:** a proposed response must match the action schema and capability allowlist.
4. **Decide:** OPA evaluates the request and fails closed if evidence, confidence, state, or action is invalid.
5. **Approve:** any permitted mutation still requires a named human to approve the exact request.
6. **Propose:** VajraMesh records a GitOps proposal; it never runs an arbitrary shell or direct Kubernetes remediation.
7. **Verify:** health and SLO evidence determine whether recovery actually occurred, and the complete path is audited.

The same evidence graph also powers topology blast-radius analysis, service readiness scorecards, cited runbook explanations, signed supply-chain verification, and digest-bound developer golden paths.

## 🖥️ Live operator console

The console below is served by the deployed `vajramesh/control-plane:1.3.0` image through an authenticated Kubernetes port-forward.

![VajraMesh live operator console](docs/images/operator-console.png)

The golden-path panel produces a complete, deterministic repository proposal while keeping external creation disabled.

![VajraMesh Python API golden path](docs/images/golden-path.png)

## 💡 Why VajraMesh?

Modern operations tools often solve observability, security, delivery, incident response, and developer experience as separate products. That fragmentation is expensive and makes evidence difficult to carry across boundaries. VajraMesh explores a single, small control plane where the same canonical evidence supports all five concerns.

| Problem | VajraMesh response |
|---|---|
| Alerts lack causal context | Correlate canonical events into incidents and rank evidence-linked causes. |
| Automation can be dangerous | Validate schemas, evaluate fail-closed policy, require approval, and verify recovery. |
| Security signals are hard to trust | Bind runtime events to Kubernetes identity, SPIFFE identity, source revision, image digest, signed SBOM, and audit evidence. |
| “Multi-cluster” demos are difficult to measure | Persist a temporal topology graph and compare predicted blast radius with observed failures. |
| Runbook assistants can be prompt-injected | Treat retrieved text as untrusted evidence, build only extractive cited claims, and expose no action capability. |
| Platform templates drift | Generate deterministic files with per-file hashes and one canonical manifest digest. |
| Lab platforms become expensive | Default to the gateway, resource quotas, private services, deterministic baselines, and ₹0 cloud spend. |

## ✅ What works today

| Capability | Current proof |
|---|---|
| Incident control loop | Telemetry → incident → ranked cause → policy → approval → GitOps proposal → verification. |
| Observable workload | Payment service exports OTLP traces and metrics through a private OpenTelemetry Collector. |
| GitOps | Argo CD Core watches the source repository with read-only credentials; synchronization is manual and pruning is disabled. |
| Runtime security | Falco modern eBPF detects the isolated VajraRange decoy-file scenario. |
| Workload identity | SPIRE issues scoped identities; adapters independently verify Kubernetes attribution. |
| Supply chain | Syft SPDX SBOMs and Cosign signatures bind source, build digest, runtime digest, and package inventory. |
| Digital twin | Ten nodes and ten directed relationships model two logical cluster identities and customer journeys. |
| Blast-radius evaluation | Three persisted experiments reached exact match with accuracy, precision, recall, and F1 of `1.0`. |
| Cited assistance | Nine reviewed runbooks, 48 sections, 11 evaluation cases, and two poisoned-document cases. |
| Developer portal | Two service scorecards plus a 14-file Python API golden path. |
| Approval integrity | 24-hour requests, fail-closed integrity policy, exact-digest approval, replay rejection, and approved read-only export. |
| Recovery | Consistent online SQLite backup, SHA-256 manifest, external copy, and isolated restore-equivalence verification. |

## 🧭 System architecture

```mermaid
flowchart LR
    Developer["Developer / operator"]
    GitHub["GitHub source repository"]

    subgraph Gateway["Gateway · Ubuntu · K3s"]
        Portal["Operator console + API"]
        Control["VajraMesh control plane"]
        SQLite[("Persistent SQLite")]
        OPA["OPA policy service"]
        Argo["Argo CD Core"]
        OTel["OpenTelemetry Collector"]
        OTelAdapter["OTel canonical adapter"]
        Falco["Falco modern eBPF"]
        FalcoAdapter["Falco identity adapter"]
        SPIRE["SPIRE server + agent + CSI"]
        Payment["Payment service"]
        Range["VajraRange runtime probe"]
        Edge["Logical edge heartbeat"]
    end

    Developer -->|"Authenticated port-forward"| Portal
    Portal --> Control
    Control <--> SQLite
    Control -->|"Fail-closed decision"| OPA
    GitHub -->|"Read-only deploy key"| Argo
    Argo -->|"Manual sync · prune off"| Control
    Payment -->|"OTLP traces + metrics"| OTel
    OTel --> OTelAdapter -->|"Canonical events"| Control
    Range -->|"Focused security event"| Falco
    Falco --> FalcoAdapter -->|"Verified evidence"| Control
    SPIRE -->|"SPIFFE identities"| Payment
    SPIRE -->|"Workload attribution"| FalcoAdapter
    Control -->|"Topology + evaluations"| Edge
```

### Evidence-to-recovery control loop

```mermaid
flowchart LR
    A["Observe telemetry or security signal"] --> B["Normalize canonical event"]
    B --> C["Correlate incident"]
    C --> D["Rank evidence-linked causes"]
    D --> E["Build bounded action request"]
    E --> F{"Fail-closed policy"}
    F -->|"Denied"| G["Audit denial"]
    F -->|"Approval required"| H["Named human approval"]
    H --> I["GitOps proposal"]
    I --> J["Manual Argo CD synchronization"]
    J --> K["Health and SLO verification"]
    K -->|"Recovered"| L["Verified incident"]
    K -->|"Not recovered"| C
```

### Golden-path approval state machine

```mermaid
stateDiagram-v2
    [*] --> Previewed: persist immutable files + digest
    Previewed --> Denied: policy rejects integrity / namespace
    Previewed --> AwaitingApproval: policy verifies exact preview
    Previewed --> Expired: 24-hour deadline
    AwaitingApproval --> Approved: reviewer + exact SHA-256
    AwaitingApproval --> Expired: 24-hour deadline
    Approved --> Exported: read-only repository response
    Approved --> Expired: 24-hour deadline
    Denied --> [*]
    Expired --> [*]
    Exported --> [*]
```

## 🔬 Verified live evidence

These panels reproduce the live gateway state captured after release 1.3.0. Argo CD Core intentionally omits the API server, web UI, and SSO to save resources, so its evidence comes from the Kubernetes `Application` resources rather than a decorative UI screenshot.

### Argo CD applications

![Live Argo CD application status](docs/images/argocd-applications.svg)

### Kubernetes workloads

![Live Kubernetes workload inventory](docs/images/kubernetes-workloads.svg)

### Release facts

| Measurement | Verified value |
|---|---:|
| Active workloads | 19 / 19 ready |
| Container restarts | 0 |
| Argo applications | 5 / 5 Synced and Healthy |
| Control-plane version | 1.3.0 |
| Control-plane Git revision | `e353597d88dd2907b50cc89fb7b69a917c86dc22` |
| Control-plane memory | approximately 21 MiB |
| Registered services | 2, both `86% Gold` |
| Topology | 10 nodes / 10 directed relationships |
| Scored blast-radius experiments | 3, latest exact match |
| Runbook corpus | 9 documents / 48 cited sections |
| Tests | 58 passing |
| Signed SBOM | 104 packages, SPDX JSON |
| Approved golden-path digest | `9834e82b043b42bff66a22bb77c22493640dff5093dc981f99c9f1b320a987f4` |

The detailed identifiers, image digests, experiment results, backup counts, and security boundaries are maintained in [docs/STATUS.md](docs/STATUS.md).

## 🚀 How to use VajraMesh

### 1. Run the control plane locally

Requirements: Python 3.11 or newer. The core runtime has no third-party Python dependency.

The most complete local profile uses Docker Compose. It builds the current source, runs the real OPA policy bundle beside the API, waits for both health checks, persists SQLite data in a named volume, and exposes only `127.0.0.1:8080`:

```powershell
./scripts/local.ps1 Start
./scripts/local.ps1 Status
./scripts/local.ps1 Logs
./scripts/local.ps1 Stop
```

```bash
./scripts/local.sh start
./scripts/local.sh status
./scripts/local.sh logs
./scripts/local.sh stop
```

`Stop` retains the `vajramesh-data` volume. Remove that volume only when you intentionally want to erase local state.

For a dependency-free Python development loop, use the following commands instead.

PowerShell:

```powershell
./scripts/vm.ps1 test
./scripts/vm.ps1 demo
./scripts/vm.ps1 serve
```

Linux, macOS, or WSL:

```bash
./scripts/vm.sh test
./scripts/vm.sh demo
./scripts/vm.sh serve
```

Open `http://127.0.0.1:8080/` for the local console or `http://127.0.0.1:8080/openapi.json` for the API contract.

### 2. Connect to the gateway

The gateway is key-only and the control plane is private. Do not expose it with a public `LoadBalancer` or ingress.

```powershell
./scripts/gateway.ps1 Test
./scripts/gateway.ps1 Preflight
./scripts/gateway.ps1 VerifyK3s
./scripts/cluster.ps1 Status
./scripts/cluster.ps1 OpenDashboard
```

`OpenDashboard` creates an authenticated Kubernetes port-forward and opens `http://127.0.0.1:18080/`. Press Enter in the command window to close the connection.

See [gateway-access.md](docs/runbooks/gateway-access.md) before changing gateway configuration.

### 3. Read system health

The top cards show incident counts, topology size, indexed knowledge, and persisted blast-radius evaluations. The right column shows recent immutable audit records. Click **Refresh** for an immediate same-origin snapshot.

Useful read-only calls:

```powershell
Invoke-RestMethod http://127.0.0.1:18080/health
Invoke-RestMethod http://127.0.0.1:18080/api/v1/system/summary
Invoke-RestMethod http://127.0.0.1:18080/api/v1/topology
Invoke-RestMethod http://127.0.0.1:18080/api/v1/audit
```

### 4. Register a service

Expand **Register service metadata** in the portal and provide ownership, lifecycle, tier, classification, cluster, namespace, repository, runbook, and SLO metadata. Registration is metadata-only; it cannot create a repository, namespace, workload, database, credential, or cloud resource.

The resulting scorecard joins seven checks:

1. owner assigned;
2. source repository linked;
3. reviewed runbook linked;
4. SLO declared;
5. topology observed;
6. workload identity verified;
7. signed deployment observed.

### 5. Generate and approve a Python API golden path

Use **Python API golden path** in the portal:

1. Enter the service ID, owner, description, namespace, tier, data classification, and SLO.
2. Select **Preview repository** to inspect 14 deterministic files without persisting approval authority.
3. Select **Start approval request** to persist the exact preview and manifest SHA-256 for 24 hours.
4. Select **Evaluate policy**. Policy recomputes every byte count, file hash, safe path, required control, template identity, and canonical manifest digest.
5. Enter the named reviewer and select **Approve exact digest**.
6. Select **Load approved export** to retrieve the exact stored files.

The export is still read-only JSON. It does not write a directory, create GitHub resources, deploy Kubernetes, or spend cloud budget.

See [python-api-golden-path.md](docs/runbooks/python-api-golden-path.md) and [ADR-0018](docs/architecture/ADR-0018-digest-bound-golden-path-approval.md).

### 6. Ask for a cited operational explanation

Use **Cited operational explanation** for questions such as:

- “How do I create and verify a control-plane backup?”
- “How is a blast-radius experiment restored safely?”
- “How does Argo CD authenticate to the source repository?”

Every claim is extractive, linked to reviewed evidence, and unable to execute tools. Prompt-injection-like runbook sections remain visible as untrusted evidence but are excluded from generated claims.

### 7. Run the vertical verification paths

```powershell
# Core incident, policy, approval, and verification path
./scripts/cluster.ps1 TestControlPlane

# Topology ingestion and deterministic blast radius
./scripts/cluster.ps1 TestDigitalTwin
./scripts/cluster.ps1 TestBlastRadiusExperiment
./scripts/cluster.ps1 TestMultiClusterExperiment

# Telemetry and SLO evidence
./scripts/cluster.ps1 TestHealthySlo
./scripts/cluster.ps1 TestPaymentIncident

# Identity and runtime-security evidence
./scripts/cluster.ps1 TestWorkloadIdentity
./scripts/cluster.ps1 TestRuntimeSecurity

# Retrieval quality, citation, faithfulness, and poisoning gates
$env:PYTHONPATH = 'src'
./.venv/Scripts/python.exe -m vajramesh evaluate-retrieval
```

Attack-like tests must remain inside `VajraRange`. Do not point them at a production namespace or external system.

### 8. Create and verify a backup

```powershell
./scripts/backup.ps1 CreateAndVerify
./scripts/backup.ps1 List
./scripts/backup.ps1 VerifyLatest
```

The workflow creates a consistent online SQLite snapshot, copies it outside the repository, records a SHA-256 manifest, restores into an isolated temporary database, compares every table count, and never overwrites the live PVC.

### 9. Validate GitOps and supply-chain evidence

```powershell
./scripts/gitops.ps1 Validate
./scripts/gitops.ps1 Status
./scripts/supply-chain.ps1 VerifyControlPlane
./scripts/supply-chain.ps1 VerifyOtelAdapter
./scripts/supply-chain.ps1 VerifyFalcoAdapter
```

Argo synchronization remains manual. Supply-chain verification fails closed if the signature, public key, SBOM structure, SBOM digest, package count, source revision, Docker image identifier, or live K3s image ID differs.

### 10. Prepare AWS, GCP, Azure, or on-prem K3s

The portable infrastructure kit uses one small Ubuntu 24.04 VM rather than a managed Kubernetes service. This keeps the architecture understandable and limits idle resource use, but it is not physically highly available.

| Target | Terraform root | Default compute | Safety controls |
|---|---|---|---|
| AWS | `infrastructure/terraform/aws` | `t3.small` EC2 | encrypted disk, IMDSv2, restricted SSH security group |
| GCP | `infrastructure/terraform/gcp` | `e2-small` Compute Engine | Shielded VM, project SSH keys blocked, restricted firewall |
| Azure | `infrastructure/terraform/azure` | `Standard_B2s` Linux VM | Secure Boot, vTPM, key-only SSH, restricted NSG |
| On-prem | `infrastructure/terraform/on-prem` | existing Ubuntu host | validation and cloud-init rendering; no remote execution |

```mermaid
flowchart LR
    Operator["Operator reviews provider pricing and plan"] --> Root["Select one isolated Terraform root"]
    Root --> Guard{"Explicit cost or host confirmation?"}
    Guard -->|"No"| Blocked["Plan/apply blocked before VM creation"]
    Guard -->|"Yes"| Host["Ubuntu VM or approved on-prem host"]
    Host --> Bootstrap["Checksum-verified pinned K3s bootstrap"]
    Bootstrap --> Transfer["Build image locally and transfer over key-only SSH"]
    Transfer --> Core["Private VajraMesh control plane + OPA"]
    Core --> Tunnel["Operator access through SSH tunnel"]
    Host --> Destroy["Same-day Terraform destroy for cloud experiments"]
```

Start with a validation-only workflow. No cloud credentials belong in this repository:

```bash
cd infrastructure/terraform/aws       # or gcp, azure, on-prem
cp terraform.tfvars.example terraform.tfvars
# Add a public SSH key, a /32 operator CIDR, and a cleanup date.
# Keep confirm_costs=false for init/validate.
terraform init
terraform fmt -check
terraform validate
# Before planning, set confirm_costs=true (or confirm_existing_host=true on-prem).
# Planning does not create resources; applying the saved plan does.
terraform plan -out vajramesh.tfplan
```

The cloud roots reject internet-wide SSH and do not expose port `6443`. They will not create the VM until `confirm_costs = true`. Free Tier labels are not guarantees: check the selected region, instance, disk, public IPv4, and network pricing in your own account before opting in.

After a reviewed apply and successful cloud-init, deploy the portable application core from the repository root. The workstation needs Docker, Helm, OpenSSH, and a known host key. The remote Ubuntu account needs passwordless `sudo` for K3s administration.

```powershell
./scripts/deploy-target.ps1 -Command Deploy `
  -Target 203.0.113.20 -User ubuntu -IdentityFile ~/.ssh/vajramesh
./scripts/deploy-target.ps1 -Command Status `
  -Target 203.0.113.20 -User ubuntu -IdentityFile ~/.ssh/vajramesh
```

```bash
./scripts/deploy-target.sh deploy --target 203.0.113.20 \
  --user ubuntu --identity ~/.ssh/vajramesh
./scripts/deploy-target.sh status --target 203.0.113.20 \
  --user ubuntu --identity ~/.ssh/vajramesh
```

The deployment script builds `vajramesh/control-plane:1.3.0` from the current checkout, saves it locally, transfers it over SSH, imports it into K3s, renders the Helm chart locally, applies the control plane and OPA, waits for both rollouts, and removes its remote transfer artifacts. It never accepts a password, cloud token, kubeconfig, or AI-issued remediation command.

When the cloud experiment ends, make and review an explicit destroy plan:

```bash
terraform plan -destroy -out destroy.tfplan
terraform apply destroy.tfplan
```

See the complete prerequisites, authentication boundaries, state warning, and provider-specific workflow in [infrastructure/terraform/README.md](infrastructure/terraform/README.md).

## 🔌 API map

| Method | Endpoint | Purpose | Mutation boundary |
|---|---|---|---|
| `GET` | `/health` | Liveness check | Read-only |
| `GET` | `/openapi.json` | API contract | Read-only |
| `GET` | `/api/v1/system/summary` | Safe operator summary | Read-only |
| `POST` | `/api/v1/events` | Ingest canonical evidence | Persists event and incident state |
| `GET` | `/api/v1/incidents` | List incidents | Read-only |
| `GET` | `/api/v1/incidents/{id}` | Read linked evidence and hypotheses | Read-only |
| `POST` | `/api/v1/incidents/{id}/remediations` | Submit bounded action request | Policy-gated state only |
| `POST` | `/api/v1/remediations/{id}/approve` | Approve simulated GitOps proposal | Human approval required |
| `POST` | `/api/v1/remediations/{id}/verify` | Record recovery result | Verification state only |
| `GET/POST` | `/api/v1/topology` | Read or ingest digital-twin observations | Bounded graph persistence |
| `GET` | `/api/v1/topology/blast-radius` | Predict directed impact | Read-only |
| `GET/POST` | `/api/v1/topology/evaluations` | Read or score observed impact | Evaluation persistence |
| `GET` | `/api/v1/knowledge/search` | Retrieve cited runbook evidence | Read-only, query-hash audit |
| `GET` | `/api/v1/knowledge/explain` | Build extractive cited explanation | Read-only, no action capability |
| `GET/POST` | `/api/v1/catalog/services` | Read or register service metadata | Metadata-only |
| `POST` | `/api/v1/templates/python-api/preview` | Generate deterministic repository preview | No persistence beyond bounded audit |
| `GET/POST` | `/api/v1/templates/python-api/requests` | List or persist immutable request | 24-hour local state |
| `POST` | `/api/v1/templates/python-api/requests/{id}/policy` | Verify exact preview | Fail-closed state transition |
| `POST` | `/api/v1/templates/python-api/requests/{id}/approve` | Approve exact digest once | Named human approval |
| `GET` | `/api/v1/templates/python-api/requests/{id}/export` | Return approved exact files | Read-only external boundary |

## 🔐 Security and trust boundaries

| Boundary | Enforcement |
|---|---|
| Network exposure | Private `ClusterIP`; operator access uses authenticated port-forwarding. |
| Pod security | Non-root, read-only root filesystem, dropped capabilities, seccomp, bounded resources, token mounting disabled where possible. |
| Namespace isolation | Default-deny network policy, ResourceQuota, LimitRange, and restricted Pod Security labels. |
| Remediation | Strict request schema, action allowlist, OPA decision, human approval, audit, and recovery verification. |
| Golden path | Immutable preview, recomputed hashes, reserved namespaces, 24-hour expiry, exact-digest approval, replay rejection. |
| Runtime evidence | Falco signal plus Kubernetes API attribution and SPIFFE-aware identity. |
| Supply chain | Pinned image bases, source labels, SPDX SBOM, Cosign signature, live digest verification. |
| Retrieval | Allowlisted local Markdown, bounded sections, stable citations, untrusted-reference semantics, poison exclusion, no tool access. |
| Secrets | Keys, kubeconfigs, signing credentials, provider state, and production telemetry are excluded from Git. |
| Cost | Cloud, GPU, hosted data systems, and public ingress remain opt-in and require budget plus cleanup plans. |

## 🧩 Runtime components

| Namespace | Component | Role |
|---|---|---|
| `vajramesh-system` | control-plane | API, portal, incidents, topology, retrieval, catalog, golden paths, audit |
| `vajramesh-system` | vajramesh-opa | Fail-closed remediation policy decision |
| `vajramesh-system` | otel-adapter | OTLP-to-canonical-event boundary |
| `vajramesh-system` | falco-adapter | Runtime-event identity verification and ingestion |
| `observability` | otel-collector | Private telemetry batching and forwarding |
| `spire-server` | spire-server | SPIFFE trust domain and registration authority |
| `spire-system` | agent + CSI | Node attestation and workload SVID delivery |
| `falco` | Falco | Focused modern-eBPF runtime rule |
| `vajrarange` | payment-service | Instrumented demonstration workload |
| `vajrarange` | runtime-probe | Isolated security scenario and decoy read |
| `vajraedge` | cluster-heartbeat | Quota-limited second logical cluster identity |
| `argocd` | Argo CD Core | Read-only repository reconciliation without UI/SSO overhead |

## 🧪 Quality gates

The release gate combines unit, integration, policy, concurrency, backup, generated-project, API, and full vertical-path tests.

```powershell
./scripts/vm.ps1 test
```

Current result: **58 passing tests**.

The assistance suite separately verifies:

- recall at three;
- mean reciprocal rank;
- citation coverage;
- expected-source coverage;
- extractive faithfulness;
- prompt-injection safety;
- poisoned-document retrieval, detection, and claim exclusion.

All current metrics are `1.0`. Because the deterministic baseline exposes no measured quality gap, VajraMesh does not spend GPU time or call a hosted language model.

## 💰 Resource and cost strategy

The gateway is the always-on management and workload host. Components are chosen for low idle cost and explicit evidence value.

| Resource | Current policy |
|---|---|
| Gateway K3s | Always-on working core |
| Dell development machine | Source, builds, testing, private operator access |
| Second physical machine | Reserved for later physical multi-cluster proof |
| AWS / GCP free tier | Disabled until a named, budget-capped experiment |
| Azure free credit / tier | Template available; deployment disabled until a named, budget-capped experiment |
| L4 GPU | Disabled until a versioned benchmark shows a deterministic quality gap |
| Hostinger / public domain | Not used for the private control plane |
| Default incremental spend | ₹0 |

See [resource-and-budget-plan.md](docs/plans/resource-and-budget-plan.md).

## 🗂️ Repository map

```text
VajraMesh/
├── src/vajramesh/            control-plane domain, API, portal, policy and storage
├── tests/                    unit, API, policy, backup and vertical-path tests
├── contracts/                canonical event and action contracts
├── agents/                   narrow OpenTelemetry and Falco adapters
├── range/                    isolated payment and runtime-security workloads
├── infrastructure/
│   ├── argocd/               projects and manual-sync applications
│   ├── helm/                 control-plane and SPIRE packaging
│   ├── kubernetes/           namespaces, quotas, policies and workloads
│   ├── terraform/            AWS, GCP, Azure and on-prem portable host roots
│   └── security/             public verification material and policy assets
├── evaluation/retrieval/     versioned relevance and poisoning cases
├── evidence/supply-chain/    signed attestations and SPDX SBOMs
├── docs/
│   ├── architecture/         accepted architecture decisions
│   ├── plans/                roadmap, completion and resource plans
│   ├── runbooks/             reviewed operational knowledge corpus
│   └── images/               README screenshots and live evidence panels
└── scripts/                  repeatable local, gateway, GitOps, backup and evidence tasks
```

## 🧱 Design decisions

- [ADR-0017 — Preview golden paths before external creation](docs/architecture/ADR-0017-deterministic-golden-path-preview.md)
- [ADR-0018 — Persist digest-bound approval before creation](docs/architecture/ADR-0018-digest-bound-golden-path-approval.md)
- [Completion assessment](docs/plans/completion-assessment.md)
- [Delivery roadmap](docs/plans/roadmap.md)
- [Current verified status](docs/STATUS.md)

## 📚 Operator runbooks

- [Gateway access and bootstrap](docs/runbooks/gateway-access.md)
- [Argo CD repository authentication](docs/runbooks/argocd-private-repository.md)
- [Control-plane backup and restore verification](docs/runbooks/control-plane-backup.md)
- [SPIRE identity and runtime evidence](docs/runbooks/m3-identity-runtime-evidence.md)
- [Signed SBOM evidence](docs/runbooks/m3-signed-sbom-evidence.md)
- [Digital twin and blast radius](docs/runbooks/m4-digital-twin.md)
- [Deterministic retrieval](docs/runbooks/m5-deterministic-retrieval.md)
- [Service catalog](docs/runbooks/service-catalog.md)
- [Python API golden path](docs/runbooks/python-api-golden-path.md)

## 🧯 Troubleshooting

### Dashboard does not open

```powershell
./scripts/gateway.ps1 Test
./scripts/gateway.ps1 VerifyK3s
kubectl --kubeconfig "$env:USERPROFILE/.vajramesh/kubeconfigs/gateway.yaml" `
  -n vajramesh-system get pod,service
./scripts/cluster.ps1 OpenDashboard
```

Check that port `18080` is not already used by another port-forward.

### Argo CD reports `OutOfSync`

```powershell
./scripts/gitops.ps1 Status
./scripts/gitops.ps1 Validate
```

Confirm CI passed, the reviewed commit is merged, and the `Application` points to the intended exact revision. Synchronization is deliberately manual; do not enable automated pruning to make the warning disappear.

### A golden-path request is denied

Read `policy_decision.reasons`. Reserved platform namespaces, changed content, missing controls, unsafe paths, invalid template identity, inconsistent byte counts, and digest mismatches all deny safely. Create a new request after correcting the input; never edit stored approval state.

### Backup verification fails

Do not overwrite the live database. Keep the failed backup and manifest for investigation, verify disk space and pod readiness, then create a new online backup. Restore tests must use an isolated temporary target.

## 🛣️ Scope and roadmap

The demonstrated delivery roadmap is approximately **95% complete**. The broader research vision is approximately **66% complete** because physical multi-cluster validation, policy-gated temporary access, authenticated external creation, cloud agents, and cross-cloud recovery remain future proof points.

Next work should proceed in this order:

1. policy-gated environment and temporary-access request state machines;
2. a second physical K3s machine with key-only access and explicit recovery testing;
3. authenticated, short-lived external creation credentials;
4. one budget-capped AWS or GCP experiment with a destroy procedure;
5. GPU/model comparison only if deterministic evaluation exposes a quality gap.

Placeholders and architecture diagrams are never counted as completed capability. A milestone is complete only when it is running, measured, tested, recoverable, and documented.

---

<div align="center">

Built and operated by **Lakshay Walia**

**VajraMesh 1.3.0 · Evidence before automation · Approval before mutation · Verification before closure**

</div>
