param(
    [Parameter(Position = 0)]
    [ValidateSet('Test', 'Preflight', 'Bootstrap', 'PrepareK3s', 'InstallK3s', 'VerifyK3s', 'FetchKubeconfig', 'Shell')]
    [string]$Command = 'Test',
    [string]$HostAddress = '192.168.1.18',
    [string]$User = 'lw'
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$KeyPath = Join-Path $env:USERPROFILE '.ssh\vajramesh_gateway_ed25519'
$Target = "${User}@${HostAddress}"
$SshOptions = @(
    '-i', $KeyPath,
    '-o', 'IdentitiesOnly=yes',
    '-o', 'PasswordAuthentication=no',
    '-o', 'KbdInteractiveAuthentication=no',
    '-o', 'StrictHostKeyChecking=yes',
    '-o', 'ConnectTimeout=8'
)

if (-not (Test-Path -LiteralPath $KeyPath)) {
    throw "Gateway private key not found: $KeyPath"
}

function Invoke-RemoteScript {
    param(
        [Parameter(Mandatory)]
        [string]$Path,
        [switch]$Sudo
    )

    $bytes = [System.IO.File]::ReadAllBytes($Path)
    $payload = [Convert]::ToBase64String($bytes)

    if ($Sudo) {
        $CredentialFile = Join-Path $env:USERPROFILE '.vajramesh\secrets\gateway-lw-password.clixml'
        if (-not (Test-Path -LiteralPath $CredentialFile)) {
            throw "DPAPI gateway credential not found: $CredentialFile"
        }
        $RemotePath = "/tmp/vajramesh-$([System.IO.Path]::GetFileName($Path))"
        & ssh @SshOptions $Target "umask 077; printf %s $payload | base64 -d > $RemotePath"
        if ($LASTEXITCODE -ne 0) {
            throw "Failed to stage remote script with exit code $LASTEXITCODE"
        }
        $SecurePassword = Import-Clixml -LiteralPath $CredentialFile
        $PlainPassword = [Net.NetworkCredential]::new('', $SecurePassword).Password
        try {
            $RemoteCommand = "sudo -S -k -p '' bash $RemotePath; code=`$?; rm -f $RemotePath; exit `$code"
            $PlainPassword | & ssh @SshOptions $Target $RemoteCommand
        } finally {
            Remove-Variable PlainPassword -ErrorAction SilentlyContinue
        }
    } else {
        & ssh @SshOptions $Target "printf %s $payload | base64 -d | bash"
    }
    if ($LASTEXITCODE -ne 0) {
        throw "Remote script failed with exit code $LASTEXITCODE"
    }
}

switch ($Command) {
    'Test' {
        & ssh @SshOptions $Target 'echo ssh=ok; hostname'
    }
    'Preflight' {
        Invoke-RemoteScript -Path (Join-Path $ProjectRoot 'infrastructure\gateway\preflight.sh')
    }
    'Bootstrap' {
        Invoke-RemoteScript -Path (Join-Path $ProjectRoot 'infrastructure\gateway\bootstrap.sh') -Sudo
    }
    'PrepareK3s' {
        Invoke-RemoteScript -Path (Join-Path $ProjectRoot 'infrastructure\gateway\prepare-k3s.sh') -Sudo
    }
    'InstallK3s' {
        Invoke-RemoteScript -Path (Join-Path $ProjectRoot 'infrastructure\gateway\install-k3s.sh') -Sudo
    }
    'VerifyK3s' {
        Invoke-RemoteScript -Path (Join-Path $ProjectRoot 'infrastructure\gateway\verify-k3s.sh') -Sudo
    }
    'FetchKubeconfig' {
        $CredentialFile = Join-Path $env:USERPROFILE '.vajramesh\secrets\gateway-lw-password.clixml'
        $KubeconfigDirectory = Join-Path $env:USERPROFILE '.vajramesh\kubeconfigs'
        $KubeconfigFile = Join-Path $KubeconfigDirectory 'gateway.yaml'
        if (-not (Test-Path -LiteralPath $CredentialFile)) {
            throw "DPAPI gateway credential not found: $CredentialFile"
        }
        $SecurePassword = Import-Clixml -LiteralPath $CredentialFile
        $PlainPassword = [Net.NetworkCredential]::new('', $SecurePassword).Password
        try {
            $Lines = $PlainPassword | & ssh @SshOptions $Target "sudo -S -k -p '' cat /etc/rancher/k3s/k3s.yaml"
            if ($LASTEXITCODE -ne 0) {
                throw "Failed to retrieve kubeconfig with exit code $LASTEXITCODE"
            }
        } finally {
            Remove-Variable PlainPassword -ErrorAction SilentlyContinue
        }
        $Content = (($Lines -join "`n") + "`n").Replace('127.0.0.1', $HostAddress)
        if (-not (Test-Path -LiteralPath $KubeconfigDirectory)) {
            New-Item -ItemType Directory -Path $KubeconfigDirectory -Force | Out-Null
        }
        icacls $KubeconfigDirectory /inheritance:r /grant:r "${env:USERNAME}:(OI)(CI)F" | Out-Null
        [System.IO.File]::WriteAllText($KubeconfigFile, $Content, [Text.UTF8Encoding]::new($false))
        icacls $KubeconfigFile /inheritance:r /grant:r "${env:USERNAME}:F" | Out-Null
        Write-Host "Kubeconfig stored: $KubeconfigFile"
    }
    'Shell' {
        & ssh @SshOptions $Target
    }
}

if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}
