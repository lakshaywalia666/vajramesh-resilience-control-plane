[CmdletBinding()]
param(
    [ValidateSet("Deploy", "Status")]
    [string]$Command = "Deploy",
    [Parameter(Mandatory = $true)]
    [string]$Target,
    [string]$User = "ubuntu",
    [Parameter(Mandatory = $true)]
    [string]$IdentityFile,
    [string]$Namespace = "vajramesh",
    [string]$Version = "1.3.0"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$IdentityPath = (Resolve-Path -LiteralPath $IdentityFile).Path
$Destination = "$User@$Target"
$SshOptions = @("-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-i", $IdentityPath)

function Assert-Command([string]$Name) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) { throw "$Name is required." }
}

function Invoke-Checked([string]$Program, [string[]]$Arguments) {
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed with exit code $LASTEXITCODE" }
}

Assert-Command ssh
if ($Command -eq "Status") {
    Invoke-Checked ssh ($SshOptions + @($Destination, "sudo k3s kubectl -n '$Namespace' get pods,service,pvc -o wide"))
    exit 0
}

Assert-Command scp
Assert-Command docker
Assert-Command helm
docker info *> $null
if ($LASTEXITCODE -ne 0) { throw "Docker is installed but the engine is not running." }

$TempRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("vajramesh-deploy-" + [guid]::NewGuid().ToString("N"))
$null = New-Item -ItemType Directory -Path $TempRoot
try {
    $Image = "vajramesh/control-plane:$Version"
    $ImageArchive = Join-Path $TempRoot "control-plane.tar"
    $Manifest = Join-Path $TempRoot "release.yaml"
    $NamespaceManifest = Join-Path $TempRoot "namespace.yaml"
    $Revision = (git -C $RepoRoot rev-parse --short HEAD 2>$null)
    if (-not $Revision) { $Revision = "local" }

    Invoke-Checked docker @("build", "--build-arg", "SOURCE_REVISION=$Revision", "--tag", $Image, $RepoRoot)
    Invoke-Checked docker @("save", "--output", $ImageArchive, $Image)
    Invoke-Checked helm @(
        "template", "vajramesh", (Join-Path $RepoRoot "infrastructure/helm/vajramesh-control-plane"),
        "--namespace", $Namespace,
        "--set-string", "image.repository=vajramesh/control-plane",
        "--set-string", "image.tag=$Version",
        "--set-string", "image.pullPolicy=IfNotPresent",
        "--output-dir", (Join-Path $TempRoot "rendered")
    )

    $RenderedFiles = Get-ChildItem -Path (Join-Path $TempRoot "rendered") -Filter "*.yaml" -Recurse | Sort-Object FullName
    if (-not $RenderedFiles) { throw "Helm produced no Kubernetes manifests." }
    $RenderedFiles | ForEach-Object { Get-Content -Raw $_.FullName } | Set-Content -NoNewline -Encoding utf8 $Manifest
    @"
apiVersion: v1
kind: Namespace
metadata:
  name: $Namespace
  labels:
    app.kubernetes.io/part-of: vajramesh
"@ | Set-Content -Encoding utf8 $NamespaceManifest

    $RemoteDir = "/tmp/vajramesh-deploy-$([DateTimeOffset]::UtcNow.ToUnixTimeSeconds())"
    Invoke-Checked ssh ($SshOptions + @($Destination, "install -d -m 0700 '$RemoteDir'"))
    Invoke-Checked scp ($SshOptions + @($ImageArchive, $Manifest, $NamespaceManifest, "${Destination}:$RemoteDir/"))
    $RemoteCommand = "sudo k3s ctr images import '$RemoteDir/control-plane.tar' && sudo k3s kubectl apply -f '$RemoteDir/namespace.yaml' && sudo k3s kubectl apply -f '$RemoteDir/release.yaml' && sudo k3s kubectl -n '$Namespace' rollout status deployment/control-plane --timeout=180s && sudo k3s kubectl -n '$Namespace' rollout status deployment/vajramesh-opa --timeout=180s && rm -f '$RemoteDir/control-plane.tar' '$RemoteDir/release.yaml' '$RemoteDir/namespace.yaml' && rmdir '$RemoteDir'"
    Invoke-Checked ssh ($SshOptions + @($Destination, $RemoteCommand))
    Write-Host "VajraMesh $Version deployed to $Destination."
    Write-Host "Tunnel the private service: ssh -L 18080:127.0.0.1:18080 $Destination"
    Write-Host "Then on the server: sudo k3s kubectl -n $Namespace port-forward service/vajramesh-control-plane 18080:8080 --address 127.0.0.1"
} finally {
    $ResolvedTemp = [System.IO.Path]::GetFullPath($TempRoot)
    $SystemTemp = [System.IO.Path]::GetFullPath([System.IO.Path]::GetTempPath())
    if ($ResolvedTemp.StartsWith($SystemTemp, [StringComparison]::OrdinalIgnoreCase) -and (Test-Path -LiteralPath $ResolvedTemp)) {
        Remove-Item -LiteralPath $ResolvedTemp -Recurse -Force
    }
}
