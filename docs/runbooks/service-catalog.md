# Developer service catalog

## Scope

The catalog stores bounded service metadata and computes readiness scorecards
from existing VajraMesh evidence. Registration does not create repositories,
clusters, namespaces, databases, cloud resources, credentials, or deployments.

## Register service metadata

Use the private operator console or submit JSON to
`POST /api/v1/catalog/services`. Required fields are a canonical service ID,
name, owner, lifecycle, tier, data classification, cluster, and namespace.
Repository, reviewed runbook, and SLO target are optional so missing golden-path
requirements remain visible as scorecard gaps.

Service IDs are append-only in the current baseline. A duplicate ID or unknown
field fails closed. Repository values accept only HTTPS GitHub repository URLs,
and runbooks accept only direct `docs/runbooks/*.md` paths.

## Interpret the scorecard

Each scorecard evaluates seven deterministic checks:

1. owner assigned;
2. source repository linked;
3. reviewed runbook present in the packaged index;
4. SLO target declared;
5. service observed in the operational digital twin;
6. workload identity verified by evidence;
7. signed deployment attested by evidence.

Gold requires at least 85 percent, silver 70 percent, and bronze 50 percent.
Lower scores are marked `needs_attention`. Open incidents are reported as
operational context but do not rewrite historical readiness evidence.

## Safety and audit boundary

Catalog registration is metadata-only and returns `action_capability: false`.
The audit trail records owner, lifecycle, tier, cluster, and namespace without
executing a template or storing credentials. Provisioning and privileged-access
workflows remain separate future capabilities and must pass policy and approval
before they can mutate external systems.
