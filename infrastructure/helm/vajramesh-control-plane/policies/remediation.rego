package vajramesh.remediation

import rego.v1

prohibited_actions := {
    "run_shell",
    "kubectl",
    "delete_cluster",
    "disable_audit",
    "exfiltrate_data",
}

allowed_risks := {
    "gitops_rollback": "medium",
    "isolate_workload": "high",
    "rotate_secret": "high",
    "scale_workload": "medium",
    "apply_network_policy": "high",
}

decision := {
    "verdict": "denied",
    "risk": "prohibited",
    "reasons": ["direct or destructive execution is prohibited"],
    "approval_required": false,
} if {
    input.request.requested_action in prohibited_actions
}

decision := {
    "verdict": "denied",
    "risk": "prohibited",
    "reasons": ["action is not present in the capability allowlist"],
    "approval_required": false,
} if {
    not input.request.requested_action in prohibited_actions
    not allowed_risks[input.request.requested_action]
}

validation_reasons contains sprintf("incident state %s cannot accept a new remediation", [input.incident_status]) if {
    input.incident_status != "investigating"
}

validation_reasons contains "confidence is below the 0.60 minimum" if {
    input.request.confidence < 0.60
}

validation_reasons contains "at least one evidence reference is required" if {
    count(input.request.evidence) == 0
}

decision := {
    "verdict": "denied",
    "risk": allowed_risks[input.request.requested_action],
    "reasons": reasons,
    "approval_required": false,
} if {
    allowed_risks[input.request.requested_action]
    reasons := sort(validation_reasons)
    count(reasons) > 0
}

decision := {
    "verdict": "requires_approval",
    "risk": allowed_risks[input.request.requested_action],
    "reasons": ["mutating actions require a human approver and GitOps workflow"],
    "approval_required": true,
} if {
    allowed_risks[input.request.requested_action]
    count(validation_reasons) == 0
}
