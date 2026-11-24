[CmdletBinding()]
param(
    [ValidateSet("Start", "Stop", "Restart", "Status", "Logs", "Test")]
    [string]$Command = "Start"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$ComposeFile = Join-Path $RepoRoot "compose.yaml"

function Assert-Docker {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw "Docker is required. Install Docker Desktop (Windows/macOS) or Docker Engine with Compose v2 (Linux)."
    }
    docker info *> $null
    if ($LASTEXITCODE -ne 0) {
        throw "Docker is installed but the engine is not running. Start Docker and try again."
    }
    docker compose version *> $null
    if ($LASTEXITCODE -ne 0) {
        throw "Docker Compose v2 is required."
    }
}

function Invoke-Compose {
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Arguments)
    & docker compose --project-directory $RepoRoot -f $ComposeFile @Arguments
    if ($LASTEXITCODE -ne 0) { throw "docker compose failed with exit code $LASTEXITCODE" }
}

Assert-Docker
switch ($Command) {
    "Start" {
        Push-Location $RepoRoot
        try {
            $env:SOURCE_REVISION = (git rev-parse --short HEAD 2>$null)
            if (-not $env:SOURCE_REVISION) { $env:SOURCE_REVISION = "local" }
            Invoke-Compose up --build --detach --wait
            Invoke-RestMethod -Uri "http://127.0.0.1:8080/health" -TimeoutSec 10 | ConvertTo-Json -Depth 5
            Write-Host "VajraMesh is ready: http://127.0.0.1:8080/"
        } finally { Pop-Location }
    }
    "Stop" { Invoke-Compose down; Write-Host "VajraMesh stopped. Persistent data was retained." }
    "Restart" { Invoke-Compose down; & $PSCommandPath -Command Start }
    "Status" {
        Invoke-Compose ps
        try { Invoke-RestMethod -Uri "http://127.0.0.1:8080/health" -TimeoutSec 5 | ConvertTo-Json -Depth 5 }
        catch { Write-Warning "The API health endpoint is not reachable." }
    }
    "Logs" { Invoke-Compose logs --follow --tail 200 }
    "Test" {
        Push-Location $RepoRoot
        try {
            $env:PYTHONPATH = Join-Path $RepoRoot "src"
            if (Test-Path ".venv\Scripts\python.exe") { & ".venv\Scripts\python.exe" -m unittest discover -s tests -v }
            else { python -m unittest discover -s tests -v }
            if ($LASTEXITCODE -ne 0) { throw "Tests failed with exit code $LASTEXITCODE" }
        } finally { Pop-Location }
    }
}
