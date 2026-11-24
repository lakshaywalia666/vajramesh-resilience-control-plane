param(
    [Parameter(Position = 0)]
    [ValidateSet('serve', 'demo', 'incidents', 'audit', 'test')]
    [string]$Command = 'serve'
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$env:PYTHONPATH = Join-Path $ProjectRoot 'src'
Set-Location $ProjectRoot

$VirtualEnvPython = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
$PythonCommand = if (Test-Path -LiteralPath $VirtualEnvPython) {
    $VirtualEnvPython
} elseif (Get-Command python3 -ErrorAction SilentlyContinue) {
    (Get-Command python3).Source
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    (Get-Command python).Source
} else {
    throw 'Python 3.11+ was not found. Install Python or run through the Docker image.'
}

if ($Command -eq 'test') {
    & $PythonCommand -m unittest discover -s tests -v
} else {
    & $PythonCommand -m vajramesh $Command
}
