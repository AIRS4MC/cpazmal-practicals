# One-shot installer for the CPAZMaL winter-school practicals (native Windows / PowerShell).
#
#   .\setup.ps1                       install everything, download the data (1.5 GB), run the checks
#   .\setup.ps1 -DataFrom D:\usb      copy CPAZMaL.hdf5 from a folder or file instead of downloading
#   .\setup.ps1 -FullTest             also execute the solution notebooks (a few minutes)
#   .\setup.ps1 -SkipData / -SkipTests / -VerifyHash / -EnvOnly (environment + Jupyter kernel only)
#
# If scripts are blocked:  powershell -ExecutionPolicy Bypass -File .\setup.ps1   (or double-click setup.bat)
param(
    [string]$DataFrom = "",
    [switch]$SkipData,
    [switch]$SkipTests,
    [switch]$FullTest,
    [switch]$VerifyHash,
    [switch]$EnvOnly
)
$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

function Say($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }

if (-not $env:UV_HTTP_TIMEOUT) { $env:UV_HTTP_TIMEOUT = "300" }
$env:Path = "$env:USERPROFILE\.local\bin;$env:USERPROFILE\.cargo\bin;$env:Path"

# 1. uv ----------------------------------------------------------------------
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Say "Installing uv (Python package manager)"
    Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression
    $env:Path = "$env:USERPROFILE\.local\bin;$env:USERPROFILE\.cargo\bin;$env:Path"
}
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw "uv is installed but not on PATH. Open a new terminal and re-run this script."
}
Say ("Using " + (uv --version))

# 2. Virtual environment -----------------------------------------------------
Say "Creating the virtual environment (.venv) and installing the exact locked dependencies"
uv sync --frozen
if ($LASTEXITCODE -ne 0) {
    Write-Host "(locked install failed, retrying with a fresh resolution; versions may differ from uv.lock)"
    uv sync
    if ($LASTEXITCODE -ne 0) { throw "uv sync failed" }
}

if ($EnvOnly) {
    Say "Registering the Jupyter kernel"
    uv run --frozen cpazmal-setup kernel
    if ($LASTEXITCODE -ne 0) { throw "kernel registration failed" }
    Say "Environment ready (no data, no tests)."
    exit 0
}

# 3. Dataset, caches and self-tests ------------------------------------------
$cmd = if ($SkipTests) { "download" } else { "all" }
$cliArgs = @($cmd)
if ($DataFrom -ne "") { $cliArgs += @("--from", $DataFrom) }
if ($SkipData -and -not $SkipTests) { $cliArgs += "--skip-data" }
if ($FullTest -and -not $SkipTests) { $cliArgs += "--full" }
if ($VerifyHash) { $cliArgs += "--verify-hash" }

Say "Dataset and self-test battery"
uv run cpazmal-setup @cliArgs
if ($LASTEXITCODE -ne 0) { throw "setup finished with errors (see above)" }

$nb = if (Test-Path "notebooks/student") { "notebooks/student" } else { "notebooks" }
Say "Done. Start the practicals with:   uv run jupyter lab $nb"
