param(
    [Parameter(Position = 0)]
    [ValidateSet('BuildAndLoad', 'BuildAndLoadPayment', 'BuildAndLoadAdapter', 'BuildAndLoadFalcoAdapter')]
    [string]$Command = 'BuildAndLoad'
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Image = switch ($Command) {
    'BuildAndLoadPayment' { 'vajramesh/payment-service:0.5.0' }
    'BuildAndLoadAdapter' { 'vajramesh/otel-adapter:0.3.0' }
    'BuildAndLoadFalcoAdapter' { 'vajramesh/falco-adapter:0.2.0' }
    default { 'vajramesh/control-plane:1.3.0' }
}
$BuildContext = switch ($Command) {
    'BuildAndLoadPayment' { Join-Path $ProjectRoot 'range\applications\payment-service' }
    'BuildAndLoadAdapter' { Join-Path $ProjectRoot 'agents\otel-adapter' }
    'BuildAndLoadFalcoAdapter' { Join-Path $ProjectRoot 'agents\falco-adapter' }
    default { $ProjectRoot }
}
$SafeName = $Image.Replace('/', '-').Replace(':', '-')
$HostAddress = '192.168.1.18'
$Target = "lw@${HostAddress}"
$KeyPath = Join-Path $env:USERPROFILE '.ssh\vajramesh_gateway_ed25519'
$CredentialFile = Join-Path $env:USERPROFILE '.vajramesh\secrets\gateway-lw-password.clixml'
$Archive = Join-Path $env:TEMP "${SafeName}.tar"
$RemoteArchive = "/home/lw/${SafeName}.tar"
$SshOptions = @('-i', $KeyPath, '-o', 'IdentitiesOnly=yes', '-o', 'PasswordAuthentication=no', '-o', 'StrictHostKeyChecking=yes')
$StartedDocker = $false

try {
    $PreviousErrorAction = $ErrorActionPreference
    $ErrorActionPreference = 'SilentlyContinue'
    docker info *> $null
    $DockerAvailable = $LASTEXITCODE -eq 0
    $ErrorActionPreference = $PreviousErrorAction
    if (-not $DockerAvailable) {
        docker desktop start
        if ($LASTEXITCODE -ne 0) {
            throw 'Docker Desktop failed to start.'
        }
        $StartedDocker = $true
    }

    $SourceRevision = (& git -C $ProjectRoot rev-parse HEAD).Trim()
    if ($LASTEXITCODE -ne 0 -or $SourceRevision -notmatch '^[0-9a-f]{40}$') {
        throw 'Unable to resolve the source revision for the image build.'
    }
    docker build --pull --build-arg "SOURCE_REVISION=$SourceRevision" -t $Image $BuildContext
    if ($LASTEXITCODE -ne 0) {
        throw 'Container image build failed.'
    }
    docker save --output $Archive $Image
    if ($LASTEXITCODE -ne 0) {
        throw 'Container image export failed.'
    }
    & scp @SshOptions $Archive "${Target}:${RemoteArchive}"
    if ($LASTEXITCODE -ne 0) {
        throw 'Container image transfer failed.'
    }

    $SecurePassword = Import-Clixml -LiteralPath $CredentialFile
    $PlainPassword = [Net.NetworkCredential]::new('', $SecurePassword).Password
    try {
        $RemoteCommand = "sudo -S -k -p '' k3s ctr images import $RemoteArchive; code=`$?; rm -f $RemoteArchive; exit `$code"
        $PlainPassword | & ssh @SshOptions $Target $RemoteCommand
    } finally {
        Remove-Variable PlainPassword -ErrorAction SilentlyContinue
    }
    if ($LASTEXITCODE -ne 0) {
        throw 'Container image import failed.'
    }
} finally {
    if (Test-Path -LiteralPath $Archive) {
        $ResolvedArchive = (Resolve-Path -LiteralPath $Archive).Path
        $ResolvedTemp = (Resolve-Path -LiteralPath $env:TEMP).Path
        if (-not $ResolvedArchive.StartsWith($ResolvedTemp, [StringComparison]::OrdinalIgnoreCase)) {
            throw "Refusing to remove archive outside the temporary directory: $ResolvedArchive"
        }
        Remove-Item -LiteralPath $ResolvedArchive -Force
    }
    if ($StartedDocker) {
        docker desktop stop
    }
}

Write-Host "Image loaded into gateway K3s: $Image"
