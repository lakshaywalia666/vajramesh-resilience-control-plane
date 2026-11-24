param(
    [Parameter(Position = 0)]
    [ValidateSet('Validate', 'Status', 'InstallCore', 'RegisterRepository', 'ApplyApplication')]
    [string]$Command = 'Status',
    [string]$PrivateKeyPath = (Join-Path $env:USERPROFILE '.vajramesh\credentials\github-vajramesh-resilience-control-plane-deploy')
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Kubeconfig = Join-Path $env:USERPROFILE '.vajramesh\kubeconfigs\gateway.yaml'
$Chart = Join-Path $ProjectRoot 'infrastructure\helm\vajramesh-control-plane'
$ArgoVersion = 'v3.4.2'
$ArgoInstall = "https://raw.githubusercontent.com/argoproj/argo-cd/$ArgoVersion/manifests/core-install.yaml"

function Get-HelmPath {
    $CommandInfo = Get-Command helm -ErrorAction SilentlyContinue
    if ($CommandInfo) {
        return $CommandInfo.Source
    }
    $Bundled = Join-Path $env:USERPROFILE '.vajramesh\tools\helm\4.2.0\windows-amd64\helm.exe'
    if (Test-Path -LiteralPath $Bundled) {
        return $Bundled
    }
    throw 'Helm 4.2.0 was not found on PATH or in the VajraMesh tools directory.'
}

function Assert-Kubeconfig {
    if (-not (Test-Path -LiteralPath $Kubeconfig)) {
        throw "Gateway kubeconfig not found: $Kubeconfig"
    }
}

switch ($Command) {
    'Validate' {
        Assert-Kubeconfig
        $Helm = Get-HelmPath
        & $Helm lint $Chart
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        $Rendered = Join-Path $env:TEMP 'vajramesh-control-plane-rendered.yaml'
        try {
            & $Helm template vajramesh-control-plane $Chart --namespace vajramesh-system | Out-File -LiteralPath $Rendered -Encoding utf8
            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
            & kubectl --kubeconfig $Kubeconfig apply --dry-run=server -f $Rendered
        } finally {
            if (Test-Path -LiteralPath $Rendered) {
                $Resolved = (Resolve-Path -LiteralPath $Rendered).Path
                $TempRoot = (Resolve-Path -LiteralPath $env:TEMP).Path
                if (-not $Resolved.StartsWith($TempRoot, [StringComparison]::OrdinalIgnoreCase)) {
                    throw "Refusing to remove validation output outside the temporary directory: $Resolved"
                }
                Remove-Item -LiteralPath $Resolved -Force
            }
        }
    }
    'Status' {
        Assert-Kubeconfig
        & kubectl --kubeconfig $Kubeconfig get application,appproject -n argocd
        & kubectl --kubeconfig $Kubeconfig get pods -n argocd -o wide
    }
    'InstallCore' {
        Assert-Kubeconfig
        & kubectl --kubeconfig $Kubeconfig apply -f (Join-Path $ProjectRoot 'infrastructure\argocd\namespace.yaml')
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        & kubectl --kubeconfig $Kubeconfig apply --server-side --force-conflicts -n argocd -f $ArgoInstall
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        & kubectl --kubeconfig $Kubeconfig apply -f (Join-Path $ProjectRoot 'infrastructure\argocd\configuration.yaml')
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        & kubectl --kubeconfig $Kubeconfig set env deployment/argocd-repo-server -n argocd ARGOCD_EXEC_TIMEOUT=5m
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        & kubectl --kubeconfig $Kubeconfig rollout restart statefulset/argocd-application-controller -n argocd
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        & kubectl --kubeconfig $Kubeconfig rollout status statefulset/argocd-application-controller -n argocd --timeout=300s
        & kubectl --kubeconfig $Kubeconfig rollout status deployment/argocd-repo-server -n argocd --timeout=300s
    }
    'RegisterRepository' {
        Assert-Kubeconfig
        if (-not (Test-Path -LiteralPath $PrivateKeyPath -PathType Leaf)) {
            throw "GitHub deploy private key not found: $PrivateKeyPath"
        }
        $Secret = & kubectl --kubeconfig $Kubeconfig create secret generic repo-vajramesh-resilience-control-plane -n argocd `
            --from-literal=type=git `
            --from-literal=url=git@github.com:lakshaywalia666/vajramesh-resilience-control-plane.git `
            --from-file=sshPrivateKey=$PrivateKeyPath `
            --dry-run=client -o yaml
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        $Secret | & kubectl --kubeconfig $Kubeconfig label --local -f - `
            argocd.argoproj.io/secret-type=repository -o yaml | `
            & kubectl --kubeconfig $Kubeconfig apply -f -
    }
    'ApplyApplication' {
        Assert-Kubeconfig
        & kubectl --kubeconfig $Kubeconfig get secret repo-vajramesh-resilience-control-plane -n argocd | Out-Null
        if ($LASTEXITCODE -ne 0) {
            throw 'Argo CD repository credential is missing. Run RegisterRepository first.'
        }
        & kubectl --kubeconfig $Kubeconfig apply -f (Join-Path $ProjectRoot 'infrastructure\argocd\projects')
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        & kubectl --kubeconfig $Kubeconfig apply -f (Join-Path $ProjectRoot 'infrastructure\argocd\applications')
    }
}

if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}
