param(
    [switch]$Full
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"

if (-not (Test-Path $Python)) {
    py -3.12 -m venv (Join-Path $Root ".venv")
}

& $Python -m pip install --upgrade pip
if ($Full) {
    & $Python -m pip install -r (Join-Path $Root "requirements-full.txt")
} else {
    & $Python -m pip install -r (Join-Path $Root "requirements-base.txt")
}

& $Python -m lifeforge

