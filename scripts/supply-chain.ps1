param(
    [Parameter(Position = 0)]
    [ValidateSet(
        'InstallTools',
        'InitializeLabKey',
        'GeneratePayment',
        'VerifyPayment',
        'VerifyAndEmitPayment',
        'GenerateControlPlane',
        'VerifyControlPlane',
        'VerifyAndEmitControlPlane',
        'GenerateOtelAdapter',
        'VerifyOtelAdapter',
        'VerifyAndEmitOtelAdapter',
        'GenerateFalcoAdapter',
        'VerifyFalcoAdapter',
        'VerifyAndEmitFalcoAdapter'
    )]
    [string]$Command = 'VerifyPayment'
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Kubeconfig = Join-Path $env:USERPROFILE '.vajramesh\kubeconfigs\gateway.yaml'
$ToolRoot = Join-Path $env:USERPROFILE '.vajramesh\tools\supply-chain'
$SyftVersion = '1.50.0'
$SyftSha256 = '815ee6973ec5dff6a671d7f41b0e78835a8c45b91d5a39f4743ea1cee833d3be'
$SyftUrl = "https://github.com/anchore/syft/releases/download/v${SyftVersion}/syft_${SyftVersion}_windows_amd64.zip"
$SyftPath = Join-Path $ToolRoot "syft\${SyftVersion}\syft.exe"
$CosignVersion = '3.1.3'
$CosignSha256 = '9fe59be0eca1271873ce019061335eb1ac419b7059202e797828467ddabe33be'
$CosignUrl = "https://github.com/sigstore/cosign/releases/download/v${CosignVersion}/cosign-windows-amd64.exe"
$CosignPath = Join-Path $ToolRoot "cosign\${CosignVersion}\cosign.exe"
$CredentialRoot = Join-Path $env:USERPROFILE '.vajramesh\credentials\supply-chain'
$PrivateKeyPath = Join-Path $CredentialRoot 'lab-signing.key'
$GeneratedPublicKeyPath = Join-Path $CredentialRoot 'lab-signing.pub'
$PasswordPath = Join-Path $CredentialRoot 'lab-signing-password.clixml'
$PublicKeyPath = Join-Path $ProjectRoot 'infrastructure\security\supply-chain-lab.pub'
$Targets = @{
    Payment = [ordered]@{
        Name = 'payment-service'
        Repository = 'vajramesh/payment-service'
        Version = '0.5.0'
        Namespace = 'vajrarange'
        Selector = 'app.kubernetes.io/name=payment-service'
        Container = 'payment-service'
        ServiceAccount = 'payment-service'
        BuildPaths = @('range/applications/payment-service')
    }
    ControlPlane = [ordered]@{
        Name = 'control-plane'
        Repository = 'vajramesh/control-plane'
        Version = '1.3.0'
        Namespace = 'vajramesh-system'
        Selector = 'app.kubernetes.io/name=vajramesh-control-plane'
        Container = 'api'
        ServiceAccount = 'control-plane'
        BuildPaths = @('.dockerignore', 'Dockerfile', 'src', 'docs/runbooks', 'evaluation/retrieval')
    }
    OtelAdapter = [ordered]@{
        Name = 'otel-adapter'
        Repository = 'vajramesh/otel-adapter'
        Version = '0.3.0'
        Namespace = 'vajramesh-system'
        Selector = 'app.kubernetes.io/name=otel-adapter'
        Container = 'adapter'
        ServiceAccount = 'default'
        BuildPaths = @('agents/otel-adapter')
    }
    FalcoAdapter = [ordered]@{
        Name = 'falco-adapter'
        Repository = 'vajramesh/falco-adapter'
        Version = '0.2.0'
        Namespace = 'vajramesh-system'
        Selector = 'app.kubernetes.io/name=falco-adapter'
        Container = 'adapter'
        ServiceAccount = 'falco-adapter'
        BuildPaths = @('agents/falco-adapter')
    }
}
$TargetName = switch -Wildcard ($Command) {
    '*ControlPlane' { 'ControlPlane' }
    '*OtelAdapter' { 'OtelAdapter' }
    '*FalcoAdapter' { 'FalcoAdapter' }
    default { 'Payment' }
}
$Target = $Targets[$TargetName]
$Image = "$($Target.Repository):$($Target.Version)"
$EvidenceRoot = Join-Path $ProjectRoot "evidence\supply-chain\$($Target.Name)\$($Target.Version)"
$AttestationPath = Join-Path $EvidenceRoot "$($Target.Name)-$($Target.Version).attestation.json"
$SbomPath = Join-Path $EvidenceRoot "$($Target.Name)-$($Target.Version).spdx.json"
$BundlePath = Join-Path $EvidenceRoot "$($Target.Name)-$($Target.Version).sigstore.json"

function Assert-FileHash {
    param([string]$Path, [string]$Expected)
    $Actual = (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($Actual -ne $Expected) {
        throw "SHA-256 mismatch for $Path"
    }
}

function Get-PythonPath {
    $VirtualEnvironment = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
    if (Test-Path -LiteralPath $VirtualEnvironment -PathType Leaf) {
        return $VirtualEnvironment
    }
    $Python = Get-Command python -ErrorAction SilentlyContinue
    if ($Python -and $Python.Source -notlike '*WindowsApps*') {
        return $Python.Source
    }
    throw 'Python 3.12 was not found. Create the repository .venv before verifying evidence.'
}

function Assert-Tools {
    foreach ($Tool in @($SyftPath, $CosignPath)) {
        if (-not (Test-Path -LiteralPath $Tool -PathType Leaf)) {
            throw "Supply-chain tool missing: $Tool. Run ./scripts/supply-chain.ps1 InstallTools."
        }
    }
}

function Get-LabSigningPassword {
    if (-not (Test-Path -LiteralPath $PasswordPath -PathType Leaf)) {
        throw 'The protected lab signing password is missing. Run InitializeLabKey.'
    }
    $SecurePassword = Import-Clixml -LiteralPath $PasswordPath
    return [Net.NetworkCredential]::new('', $SecurePassword).Password
}

function Get-CanonicalTextSha256 {
    param([Parameter(Mandatory)][string]$Path)

    $Value = [IO.File]::ReadAllText($Path, [Text.Encoding]::UTF8)
    $Canonical = ($Value -replace "`r`n", "`n") -replace "`r", "`n"
    $Bytes = [Text.UTF8Encoding]::new($false).GetBytes($Canonical)
    $Hasher = [Security.Cryptography.SHA256]::Create()
    try {
        return -join ($Hasher.ComputeHash($Bytes) | ForEach-Object { $_.ToString('x2') })
    } finally {
        $Hasher.Dispose()
    }
}

function Get-LiveImageDigest {
    if (-not (Test-Path -LiteralPath $Kubeconfig -PathType Leaf)) {
        throw "Gateway kubeconfig not found: $Kubeconfig"
    }
    $Pods = & kubectl --kubeconfig $Kubeconfig get pods -n $Target.Namespace `
        -l $Target.Selector -o json | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0) { throw "Unable to query the live $($Target.Name) pod." }
    $ReadyPod = $Pods.items | Where-Object {
        -not $_.metadata.deletionTimestamp -and
        $_.status.phase -eq 'Running' -and
        ($_.status.containerStatuses | Where-Object { $_.name -eq $Target.Container -and $_.ready })
    } | Select-Object -First 1
    if (-not $ReadyPod) { throw "No ready $($Target.Name) pod was found." }
    $Status = $ReadyPod.status.containerStatuses | Where-Object name -eq $Target.Container
    $ExpectedImage = [regex]::Escape($Image) + '$'
    if ($Status.image -notmatch $ExpectedImage) {
        throw "The live image is not ${Image}: $($Status.image)"
    }
    if ($Status.imageID -notmatch '(sha256:[0-9a-f]{64})$') {
        throw "The live runtime did not report an immutable SHA-256 image ID: $($Status.imageID)"
    }
    return $Matches[1]
}

function Invoke-Verification {
    param([string]$LiveDigest)
    Assert-Tools
    $Python = Get-PythonPath
    $PreviousPythonPath = $env:PYTHONPATH
    try {
        $env:PYTHONPATH = Join-Path $ProjectRoot 'agents\supply-chain-verifier'
        $Arguments = @(
            '-m', 'supply_chain_verifier',
            '--attestation', $AttestationPath,
            '--sbom', $SbomPath,
            '--bundle', $BundlePath,
            '--public-key', $PublicKeyPath,
            '--cosign', $CosignPath
        )
        if ($LiveDigest) { $Arguments += @('--live-digest', $LiveDigest) }
        $Output = & $Python @Arguments
        if ($LASTEXITCODE -ne 0) { throw 'Supply-chain evidence verification failed.' }
        return ($Output | Out-String).Trim() | ConvertFrom-Json
    } finally {
        $env:PYTHONPATH = $PreviousPythonPath
    }
}

function Invoke-Generation {
    Assert-Tools
    foreach ($Required in @($PrivateKeyPath, $PasswordPath, $PublicKeyPath)) {
        if (-not (Test-Path -LiteralPath $Required -PathType Leaf)) {
            throw "Signing material missing: $Required. Run InitializeLabKey."
        }
    }
    $BuildPaths = [string[]]$Target.BuildPaths
    $DirtySource = & git -C $ProjectRoot status --porcelain -- @BuildPaths
    if ($DirtySource) {
        throw "Commit or remove $($Target.Name) build-context changes before generating signed evidence."
    }
    $ImageValue = & docker image inspect $Image | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0 -or -not $ImageValue) { throw "Docker image not found: $Image" }
    $ImageBuildDigest = [string]$ImageValue[0].Id
    $ImageRevision = [string]$ImageValue[0].Config.Labels.'org.opencontainers.image.revision'
    if ($ImageRevision -notmatch '^[0-9a-f]{40}$') {
        throw "Image revision label is not a full Git commit: $ImageRevision"
    }
    & git -C $ProjectRoot cat-file -e "${ImageRevision}^{commit}"
    if ($LASTEXITCODE -ne 0) { throw "Image revision is not present in this repository: $ImageRevision" }
    $LiveDigest = Get-LiveImageDigest
    New-Item -ItemType Directory -Force -Path $EvidenceRoot | Out-Null
    & $SyftPath $Image -o "spdx-json=$SbomPath"
    if ($LASTEXITCODE -ne 0) { throw 'Syft SBOM generation failed.' }
    $Sbom = Get-Content -LiteralPath $SbomPath -Raw | ConvertFrom-Json
    $SbomHash = (Get-FileHash -LiteralPath $SbomPath -Algorithm SHA256).Hash.ToLowerInvariant()
    $PublicKeyHash = Get-CanonicalTextSha256 -Path $PublicKeyPath
    $Attestation = [ordered]@{
        schemaVersion = '1.0'
        evidenceType = 'https://vajramesh.dev/evidence/supply-chain/v1'
        generatedAt = [DateTimeOffset]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')
        subject = [ordered]@{
            name = $Target.Repository
            imageTag = $Target.Version
            imageBuildDigest = $ImageBuildDigest
            imageRuntimeDigest = $LiveDigest
            namespace = $Target.Namespace
            service = $Target.Name
            serviceAccount = $Target.ServiceAccount
        }
        sbom = [ordered]@{
            format = 'spdx-json'
            file = Split-Path -Leaf $SbomPath
            sha256 = $SbomHash
            packageCount = @($Sbom.packages).Count
            tool = [ordered]@{ name = 'syft'; version = $SyftVersion }
        }
        build = [ordered]@{
            sourceRepository = 'git@github.com:lakshaywalia666/vajramesh-resilience-control-plane.git'
            commit = $ImageRevision
        }
        signature = [ordered]@{
            format = 'sigstore-bundle'
            verifier = 'cosign-key'
            publicKeySha256 = $PublicKeyHash
        }
    }
    $Json = $Attestation | ConvertTo-Json -Depth 8
    $CanonicalJson = ($Json -replace "`r`n", "`n").TrimEnd("`r", "`n") + "`n"
    [IO.File]::WriteAllText($AttestationPath, $CanonicalJson, [Text.UTF8Encoding]::new($false))
    $PlainPassword = Get-LabSigningPassword
    try {
        $env:COSIGN_PASSWORD = $PlainPassword
        & $CosignPath sign-blob --yes --key $PrivateKeyPath --bundle $BundlePath $AttestationPath
        if ($LASTEXITCODE -ne 0) { throw 'Cosign evidence signing failed.' }
    } finally {
        Remove-Item Env:COSIGN_PASSWORD -ErrorAction SilentlyContinue
        Remove-Variable PlainPassword -ErrorAction SilentlyContinue
    }
    Invoke-Verification -LiveDigest $LiveDigest | ConvertTo-Json -Depth 8
}

function Invoke-Emission {
    $LiveDigest = Get-LiveImageDigest
    $Event = Invoke-Verification -LiveDigest $LiveDigest
    $Kubectl = (Get-Command kubectl -ErrorAction Stop).Source
    $Arguments = @('--kubeconfig', $Kubeconfig, '-n', 'vajramesh-system', 'port-forward', 'service/vajramesh-control-plane', '18080:8080')
    $Forward = Start-Process -FilePath $Kubectl -ArgumentList $Arguments -WindowStyle Hidden -PassThru
    try {
        $Ready = $false
        foreach ($Attempt in 1..30) {
            try {
                Invoke-RestMethod -Uri 'http://127.0.0.1:18080/health' -TimeoutSec 1 | Out-Null
                $Ready = $true
                break
            } catch { Start-Sleep -Milliseconds 300 }
        }
        if (-not $Ready) { throw 'Control-plane port-forward did not become ready.' }
        $Result = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:18080/api/v1/events' `
            -ContentType 'application/json' -Body ($Event | ConvertTo-Json -Depth 8)
        [ordered]@{
            event = $Event.event_id
            incident = $Result.incident_id
            imageDigest = $Event.image_digest
            signatureVerified = $Event.attributes.signature_verified
            sbomVerified = $Event.attributes.sbom_verified
            packageCount = $Event.attributes.package_count
            duplicate = $Result.duplicate
        } | ConvertTo-Json
    } finally {
        if ($Forward -and -not $Forward.HasExited) {
            Stop-Process -Id $Forward.Id
            Wait-Process -Id $Forward.Id -ErrorAction SilentlyContinue
        }
    }
}

switch ($Command) {
    'InstallTools' {
        $SyftDirectory = Split-Path -Parent $SyftPath
        $CosignDirectory = Split-Path -Parent $CosignPath
        New-Item -ItemType Directory -Force -Path $SyftDirectory, $CosignDirectory | Out-Null
        $SyftArchive = Join-Path $env:TEMP "vajramesh-syft-${SyftVersion}.zip"
        $CosignDownload = Join-Path $env:TEMP "vajramesh-cosign-${CosignVersion}.exe"
        try {
            if (-not (Test-Path -LiteralPath $SyftPath -PathType Leaf)) {
                & curl.exe --fail --location --continue-at - --output $SyftArchive $SyftUrl
                if ($LASTEXITCODE -ne 0) { throw 'Syft download failed.' }
                Assert-FileHash -Path $SyftArchive -Expected $SyftSha256
                Expand-Archive -LiteralPath $SyftArchive -DestinationPath $SyftDirectory -Force
            }
            if (-not (Test-Path -LiteralPath $CosignPath -PathType Leaf)) {
                & curl.exe --fail --location --continue-at - --output $CosignDownload $CosignUrl
                if ($LASTEXITCODE -ne 0) { throw 'Cosign download failed.' }
                Assert-FileHash -Path $CosignDownload -Expected $CosignSha256
                Move-Item -LiteralPath $CosignDownload -Destination $CosignPath
            }
        } finally {
            foreach ($TemporaryFile in @($SyftArchive, $CosignDownload)) {
                if (Test-Path -LiteralPath $TemporaryFile) {
                    $ResolvedFile = (Resolve-Path -LiteralPath $TemporaryFile).Path
                    $ResolvedTemp = (Resolve-Path -LiteralPath $env:TEMP).Path
                    if (-not $ResolvedFile.StartsWith($ResolvedTemp, [StringComparison]::OrdinalIgnoreCase)) {
                        throw "Refusing to remove a tool download outside the temporary directory: $ResolvedFile"
                    }
                    Remove-Item -LiteralPath $ResolvedFile -Force
                }
            }
        }
        Assert-FileHash -Path $CosignPath -Expected $CosignSha256
        & $SyftPath version
        & $CosignPath version
    }
    'InitializeLabKey' {
        Assert-Tools
        if (Test-Path -LiteralPath $PrivateKeyPath -PathType Leaf) {
            if (-not (Test-Path -LiteralPath $PublicKeyPath -PathType Leaf)) {
                throw 'The private lab key exists but the repository public key is missing; restore it before continuing.'
            }
            Write-Host 'The encrypted lab signing key already exists; no key was replaced.'
            break
        }
        New-Item -ItemType Directory -Force -Path $CredentialRoot | Out-Null
        $RandomBytes = New-Object byte[] 32
        $Generator = [Security.Cryptography.RandomNumberGenerator]::Create()
        try { $Generator.GetBytes($RandomBytes) } finally { $Generator.Dispose() }
        $PlainPassword = [Convert]::ToBase64String($RandomBytes)
        try {
            ConvertTo-SecureString $PlainPassword -AsPlainText -Force | Export-Clixml -LiteralPath $PasswordPath
            $env:COSIGN_PASSWORD = $PlainPassword
            $KeyPrefix = Join-Path $CredentialRoot 'lab-signing'
            & $CosignPath generate-key-pair --output-key-prefix $KeyPrefix
            if ($LASTEXITCODE -ne 0) { throw 'Cosign lab key generation failed.' }
            Copy-Item -LiteralPath $GeneratedPublicKeyPath -Destination $PublicKeyPath
        } finally {
            Remove-Item Env:COSIGN_PASSWORD -ErrorAction SilentlyContinue
            Remove-Variable PlainPassword -ErrorAction SilentlyContinue
            [Array]::Clear($RandomBytes, 0, $RandomBytes.Length)
        }
        Write-Host "Encrypted private key stored outside the repository: $PrivateKeyPath"
        Write-Host "Public verification key created: $PublicKeyPath"
    }
    'GeneratePayment' { Invoke-Generation }
    'GenerateControlPlane' { Invoke-Generation }
    'GenerateOtelAdapter' { Invoke-Generation }
    'GenerateFalcoAdapter' { Invoke-Generation }
    'VerifyPayment' {
        $LiveDigest = Get-LiveImageDigest
        Invoke-Verification -LiveDigest $LiveDigest | ConvertTo-Json -Depth 8
    }
    'VerifyControlPlane' {
        $LiveDigest = Get-LiveImageDigest
        Invoke-Verification -LiveDigest $LiveDigest | ConvertTo-Json -Depth 8
    }
    'VerifyOtelAdapter' {
        $LiveDigest = Get-LiveImageDigest
        Invoke-Verification -LiveDigest $LiveDigest | ConvertTo-Json -Depth 8
    }
    'VerifyFalcoAdapter' {
        $LiveDigest = Get-LiveImageDigest
        Invoke-Verification -LiveDigest $LiveDigest | ConvertTo-Json -Depth 8
    }
    'VerifyAndEmitPayment' { Invoke-Emission }
    'VerifyAndEmitControlPlane' { Invoke-Emission }
    'VerifyAndEmitOtelAdapter' { Invoke-Emission }
    'VerifyAndEmitFalcoAdapter' { Invoke-Emission }
}
