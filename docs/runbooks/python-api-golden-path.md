# Python API golden path

## Purpose

The golden path produces a deterministic preview of a production-style Python
API repository. It helps a developer review the proposed source, deployment,
security, and service-catalog files before any external system is changed.

## Create a preview

Use the **Python API golden path** panel in the private operator console, or
send a JSON request to `POST /api/v1/templates/python-api/preview`. Provide a
lowercase service ID and namespace, a safe owner and description, tier, data
classification, and an SLO target between 90 and 100 percent.

The response contains 14 sorted files. Each file includes its UTF-8 content,
byte length, and SHA-256. The `manifest_sha256` covers the ordered path and file
digest pairs so reviewers can approve an exact preview.

## Review the security baseline

Confirm that the preview contains unit tests, health and readiness endpoints,
trace-correlated structured request telemetry, a pinned Python base image, a
non-root user, a read-only root filesystem,
dropped Linux capabilities, disabled service-account token mounting, resource
requests and limits, a private ClusterIP service, and bounded network intent.

The deployment deliberately contains `REPLACE_WITH_SIGNED_IMAGE_DIGEST`. A
real environment must reject the template until a verified signed image digest
replaces that marker.

## Approval boundary

A preview does not create a GitHub repository, Kubernetes namespace, workload,
credential, DNS record, database, or cloud resource. Select **Start approval
request** to persist the exact preview for 24 hours. Then select **Evaluate
policy**. Policy recomputes file and manifest hashes, checks mandatory controls,
rejects reserved platform namespaces, and fails closed on malformed evidence.
An allowed request enters `awaiting_approval`.

Enter the named reviewer and select **Approve exact digest**. Approval succeeds
only once, only before expiry, and only for the stored lowercase manifest
SHA-256. Select **Load approved export** to retrieve those exact stored files.
The export remains a JSON response with `action_capability: false`; it does not
write to disk or call an external service.

Changing any request field changes one or more file hashes and the manifest
hash. A changed digest requires a new review. Audit records contain the template
version, manifest digest, file count, namespace, and service ID, but not the
generated file content or description.

## Failure handling

Invalid identifiers, unsafe characters, unknown fields, invalid tiers, invalid
classifications, out-of-range SLO values, digest mismatches, invalid state
transitions, approval replay, pre-approval export, and expired requests fail
closed with HTTP 400. Denied and expired requests remain durable audit evidence.
Because the workflow has no external effects, retrying requires a new request
but no infrastructure cleanup or rollback.
