$ErrorActionPreference = 'Stop'

$CredentialDirectory = Join-Path $env:USERPROFILE '.vajramesh\secrets'
$CredentialFile = Join-Path $CredentialDirectory 'gateway-lw-password.clixml'

if (-not (Test-Path -LiteralPath $CredentialDirectory)) {
    New-Item -ItemType Directory -Path $CredentialDirectory -Force | Out-Null
}

icacls $CredentialDirectory /inheritance:r /grant:r "${env:USERNAME}:(OI)(CI)F" | Out-Null
$Password = Read-Host 'Enter the NEW gateway sudo password' -AsSecureString
if ($Password.Length -eq 0) {
    throw 'Password cannot be empty.'
}

$Password | Export-Clixml -LiteralPath $CredentialFile
icacls $CredentialFile /inheritance:r /grant:r "${env:USERNAME}:F" | Out-Null

Write-Host ''
Write-Host 'Gateway password stored with Windows DPAPI.' -ForegroundColor Green
Write-Host "Location: $CredentialFile"
Read-Host 'Press Enter to close this window'
