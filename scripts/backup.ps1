param(
    [Parameter(Position = 0)]
    [ValidateSet('CreateAndVerify', 'Create', 'VerifyLatest', 'List')]
    [string]$Command = 'CreateAndVerify'
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Kubeconfig = Join-Path $env:USERPROFILE '.vajramesh\kubeconfigs\gateway.yaml'
$BackupRoot = Join-Path $env:USERPROFILE '.vajramesh\backups\control-plane'
$VirtualEnvPython = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
$PythonCommand = if (Test-Path -LiteralPath $VirtualEnvPython) {
    $VirtualEnvPython
} elseif (Get-Command python3 -ErrorAction SilentlyContinue) {
    (Get-Command python3).Source
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    (Get-Command python).Source
} else {
    $null
}
$Namespace = 'vajramesh-system'
$RemoteBackup = $null

if (-not (Test-Path -LiteralPath $Kubeconfig)) {
    throw "Gateway kubeconfig not found: $Kubeconfig"
}
if (-not $PythonCommand) {
    throw 'Python 3.11+ was not found. Create .venv or install Python.'
}

function Initialize-BackupRoot {
    if (-not (Test-Path -LiteralPath $BackupRoot)) {
        New-Item -ItemType Directory -Path $BackupRoot -Force | Out-Null
    }
    icacls $BackupRoot /inheritance:r /grant:r "${env:USERNAME}:(OI)(CI)F" | Out-Null
}

function Get-ControlPlanePod {
    $PodJson = & kubectl --kubeconfig $Kubeconfig -n $Namespace get pod `
        -l app.kubernetes.io/name=vajramesh-control-plane -o json
    if ($LASTEXITCODE -ne 0) {
        throw 'Unable to resolve the control-plane pod.'
    }
    $Pod = @(
        (($PodJson -join "`n") | ConvertFrom-Json).items |
            Where-Object {
                -not $_.metadata.deletionTimestamp -and
                $_.status.phase -eq 'Running' -and
                @($_.status.containerStatuses | Where-Object { $_.ready }).Count -eq @($_.status.containerStatuses).Count
            } |
            Sort-Object { [DateTime]$_.metadata.creationTimestamp } -Descending
    ) | Select-Object -First 1
    if (-not $Pod) {
        throw 'No Ready, Running control-plane pod is available.'
    }
    return $Pod.metadata.name
}

function New-ControlPlaneBackup {
    Initialize-BackupRoot
    $Timestamp = [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssZ')
    $FileName = "vajramesh-control-plane-${Timestamp}.db"
    $LocalBackup = Join-Path $BackupRoot $FileName
    $RemoteBackup = "/tmp/${FileName}"
    $Pod = Get-ControlPlanePod
    try {
        $Summary = & kubectl --kubeconfig $Kubeconfig -n $Namespace exec $Pod -- `
            python -m vajramesh --database /data/vajramesh.db backup --output $RemoteBackup
        if ($LASTEXITCODE -ne 0) {
            throw 'The in-pod SQLite backup failed.'
        }
        Push-Location $BackupRoot
        try {
            $CopyOutput = @(& kubectl --kubeconfig $Kubeconfig -n $Namespace cp `
                "${Pod}:${RemoteBackup}" ".\${FileName}" 2>&1)
            $CopyExitCode = $LASTEXITCODE
            if ($CopyExitCode -ne 0 -or -not (Test-Path -LiteralPath $LocalBackup)) {
                $CopyDetail = $CopyOutput -join "`n"
                Write-Error "kubectl cp failed: $CopyDetail"
                throw 'Failed to copy the SQLite backup from the gateway.'
            }
        } finally {
            Pop-Location
        }
    } finally {
        if ($RemoteBackup -and $RemoteBackup.StartsWith('/tmp/vajramesh-control-plane-')) {
            & kubectl --kubeconfig $Kubeconfig -n $Namespace exec $Pod -- rm -f -- $RemoteBackup | Out-Null
        }
    }
    $Hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $LocalBackup).Hash.ToLowerInvariant()
    $Manifest = [ordered]@{
        createdAt = [DateTime]::UtcNow.ToString('o')
        source = "${Namespace}/${Pod}:/data/vajramesh.db"
        file = $FileName
        bytes = (Get-Item -LiteralPath $LocalBackup).Length
        sha256 = $Hash
        sqlite = (($Summary -join "`n") | ConvertFrom-Json)
    }
    $ManifestPath = "${LocalBackup}.json"
    [System.IO.File]::WriteAllText(
        $ManifestPath,
        ($Manifest | ConvertTo-Json -Depth 8) + "`n",
        [Text.UTF8Encoding]::new($false)
    )
    return $LocalBackup
}

function Test-ControlPlaneBackup {
    param([Parameter(Mandatory)][string]$BackupPath)

    $ResolvedBackup = (Resolve-Path -LiteralPath $BackupPath).Path
    $ResolvedRoot = (Resolve-Path -LiteralPath $BackupRoot).Path
    if (-not $ResolvedBackup.StartsWith($ResolvedRoot, [StringComparison]::OrdinalIgnoreCase)) {
        throw "Refusing to verify a backup outside $ResolvedRoot"
    }
    $ManifestPath = "${ResolvedBackup}.json"
    if (-not (Test-Path -LiteralPath $ManifestPath)) {
        throw "Backup manifest not found: $ManifestPath"
    }
    $Manifest = Get-Content -Raw -LiteralPath $ManifestPath | ConvertFrom-Json
    $ActualHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $ResolvedBackup).Hash.ToLowerInvariant()
    if ($ActualHash -ne $Manifest.sha256) {
        throw 'Backup SHA-256 does not match its manifest.'
    }
    $RestorePath = Join-Path $env:TEMP "vajramesh-restore-$([Guid]::NewGuid().ToString('N')).db"
    try {
        $env:PYTHONPATH = Join-Path $ProjectRoot 'src'
        & $PythonCommand -m vajramesh verify-backup --backup $ResolvedBackup --restore-target $RestorePath
        if ($LASTEXITCODE -ne 0) {
            throw 'Backup restore verification failed.'
        }
    } finally {
        if (Test-Path -LiteralPath $RestorePath) {
            $ResolvedRestore = (Resolve-Path -LiteralPath $RestorePath).Path
            $ResolvedTemp = (Resolve-Path -LiteralPath $env:TEMP).Path
            if (-not $ResolvedRestore.StartsWith($ResolvedTemp, [StringComparison]::OrdinalIgnoreCase)) {
                throw "Refusing to remove restore test outside $ResolvedTemp"
            }
            Remove-Item -LiteralPath $ResolvedRestore -Force
        }
    }
}

switch ($Command) {
    'CreateAndVerify' {
        $Backup = New-ControlPlaneBackup
        Test-ControlPlaneBackup -BackupPath $Backup
        Write-Host "Backup created and restore verified: $Backup"
    }
    'Create' {
        $Backup = New-ControlPlaneBackup
        Write-Host "Backup created: $Backup"
    }
    'VerifyLatest' {
        Initialize-BackupRoot
        $Latest = Get-ChildItem -LiteralPath $BackupRoot -Filter '*.db' -File |
            Sort-Object LastWriteTimeUtc -Descending |
            Select-Object -First 1
        if (-not $Latest) {
            throw "No control-plane backup exists under $BackupRoot"
        }
        Test-ControlPlaneBackup -BackupPath $Latest.FullName
        Write-Host "Latest backup restore verified: $($Latest.FullName)"
    }
    'List' {
        Initialize-BackupRoot
        Get-ChildItem -LiteralPath $BackupRoot -Filter '*.db' -File |
            Sort-Object LastWriteTimeUtc -Descending |
            Select-Object Name, Length, LastWriteTimeUtc
    }
}
