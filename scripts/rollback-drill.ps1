param(
    [Parameter(Position = 0)]
    [ValidateSet('Propose', 'Verify')]
    [string]$Command = 'Propose',
    [string]$RemediationId,
    [string]$DrillCommit = '3af6c6727c268fda81e97d4a297348784e2db303',
    [string]$LastKnownGood = '90ebbc7ee9353ae0535638ef318971291c8b6207'
)

$ErrorActionPreference = 'Stop'
$Kubeconfig = Join-Path $env:USERPROFILE '.vajramesh\kubeconfigs\gateway.yaml'
$Kubectl = (Get-Command kubectl -ErrorAction Stop).Source
$Arguments = @(
    '--kubeconfig', $Kubeconfig,
    '-n', 'vajramesh-system',
    'port-forward', 'service/vajramesh-control-plane',
    '18080:8080'
)
$Forward = Start-Process -FilePath $Kubectl -ArgumentList $Arguments -WindowStyle Hidden -PassThru

try {
    $Ready = $false
    foreach ($Attempt in 1..30) {
        try {
            Invoke-RestMethod -Uri 'http://127.0.0.1:18080/health' -TimeoutSec 1 | Out-Null
            $Ready = $true
            break
        } catch {
            Start-Sleep -Milliseconds 300
        }
    }
    if (-not $Ready) {
        throw 'Control-plane port-forward did not become ready.'
    }

    if ($Command -eq 'Propose') {
        $EventBody = [ordered]@{
            timestamp = (Get-Date).ToUniversalTime().ToString('o')
            cluster = 'gateway'
            namespace = 'vajramesh-system'
            service = 'control-plane'
            event_type = 'deployment.changed'
            source = 'argocd'
            commit = $DrillCommit
            image_digest = 'unavailable:0.3.1-drill'
            attributes = [ordered]@{
                correlation_key = "rollback-drill-$DrillCommit"
                argo_health = 'Progressing'
                replacement_status = 'ErrImagePull'
            }
        } | ConvertTo-Json -Depth 4
        $Ingested = Invoke-RestMethod -Method Post `
            -Uri 'http://127.0.0.1:18080/api/v1/events' `
            -ContentType 'application/json' `
            -Body $EventBody
        $Incident = Invoke-RestMethod `
            -Uri ("http://127.0.0.1:18080/api/v1/incidents/" + $Ingested.incident_id)
        $Evidence = @($Incident.events | Select-Object -ExpandProperty event_id)
        $RequestBody = [ordered]@{
            agent = 'remediation-agent'
            requested_action = 'gitops_rollback'
            target = 'infrastructure/helm/vajramesh-control-plane'
            target_revision = $LastKnownGood
            evidence = $Evidence
            confidence = 0.90
        } | ConvertTo-Json -Depth 3
        $Remediation = Invoke-RestMethod -Method Post `
            -Uri ("http://127.0.0.1:18080/api/v1/incidents/" + $Incident.incident_id + '/remediations') `
            -ContentType 'application/json' `
            -Body $RequestBody
        if ($Remediation.decision.verdict -ne 'requires_approval') {
            throw "Unexpected OPA verdict: $($Remediation.decision.verdict)"
        }
        $Approval = Invoke-RestMethod -Method Post `
            -Uri ("http://127.0.0.1:18080/api/v1/remediations/" + $Remediation.remediation_id + '/approve') `
            -ContentType 'application/json' `
            -Body '{"actor":"lakshay-walia"}'
        [ordered]@{
            incident = $Incident.incident_id
            evidence = $Evidence
            policyVerdict = $Remediation.decision.verdict
            remediation = $Remediation.remediation_id
            status = $Approval.status
            gitopsBranch = $Approval.gitops_branch
        } | ConvertTo-Json
    } else {
        if (-not $RemediationId) {
            throw 'Verify requires -RemediationId.'
        }
        $Verification = Invoke-RestMethod -Method Post `
            -Uri ("http://127.0.0.1:18080/api/v1/remediations/" + $RemediationId + '/verify') `
            -ContentType 'application/json' `
            -Body '{"actor":"verification-agent","recovered":true}'
        [ordered]@{
            remediation = $Verification.remediation_id
            status = $Verification.status
            verifiedAt = $Verification.verified_at
        } | ConvertTo-Json
    }
} finally {
    if ($Forward -and -not $Forward.HasExited) {
        Stop-Process -Id $Forward.Id
        Wait-Process -Id $Forward.Id -ErrorAction SilentlyContinue
    }
}
