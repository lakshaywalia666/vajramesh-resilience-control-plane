# Resource and budget plan

## Available infrastructure

| Resource | Planned role | Always on? |
| --- | --- | --- |
| Gateway: 10th-gen i5, 16 GB RAM, 256 GB SSD, Intel integrated graphics | Later K3s management node, lightweight control plane, PostgreSQL, NATS, core telemetry | Yes, after M0 is stable |
| Dell development machine: 11th-gen i5, 8 GB RAM, 256 GB SSD + 1 TB HDD, GTX 1650 4 GB | Coding, tests, builds, WSL sandbox, backups, small CPU/GPU experiments | As needed |
| AWS free-tier-eligible account | Short-lived VM/identity/telemetry demonstration | Experiment only |
| GCP free-tier-eligible account | Short-lived VM/identity/telemetry demonstration | Experiment only |
| L4 rental: 22 GB VRAM, 64 vCPU, 101 GB RAM, shown at ₹49.33/hour | Time-boxed model training or vLLM evaluation | Maximum two hours per approved run |
| Hostinger Business + domain | Public documentation/landing page and, only if supported, a read-only demo frontend | Existing plan only |

## ₹200 cash ceiling

No component may rely on spending this budget to function. At the shown L4 price, two hours cost about ₹98.66 before taxes or incidental fees, leaving roughly ₹101.34. The project reserves that balance rather than treating it as permission to run cloud infrastructure.

Hard gates for any paid experiment:

1. Write the hypothesis and success metric.
2. Estimate the worst-case rupee cost.
3. Receive explicit approval.
4. Set provider budget alerts and an external timer.
5. Run from a reproducible script.
6. Export only required artifacts.
7. Stop and verify billing/resource cleanup.

## Memory targets

- M0 Python + SQLite: under 250 MB.
- Gateway base control plane later: target under 8 GB steady state.
- Observability and graph/analytics stores are demand-loaded in profiles.
- Never co-host ClickHouse, Neo4j, MLflow, local LLM inference, and the full range on the gateway.

## Storage targets

- Keep databases and container layers off the gateway SSD when possible.
- Use the Dell 1 TB HDD for build cache, backups, exported telemetry, and model artifacts.
- Enforce retention before adding high-volume logs or traces.

## Cloud guardrails

- Managed Kubernetes is out of scope for free-tier experiments unless a current provider calculator proves zero cost.
- Use one small VM per cloud for identity, telemetry, or failover demonstrations.
- Infrastructure must be created and destroyed by the same OpenTofu stack.
- Apply owner, project, expiry, and cost-center tags to every resource.
- Do not place the management plane or unique data permanently in a free-tier account.
