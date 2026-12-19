# ClutchIQ one-step setup for Windows (PowerShell).
#   .\setup.ps1              quick build (150 most recent series, about 2 minutes) and start
#   .\setup.ps1 -Full        full build (all 857 series, about 5-15 minutes) and start
#   .\setup.ps1 -Port 8010   use another port
# If scripts are blocked: powershell -ExecutionPolicy Bypass -File .\setup.ps1
param([switch]$Full, [int]$Port = 8000)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Fail($msg) { Write-Host ""; Write-Host "ERROR: $msg" -ForegroundColor Red; exit 1 }

$data = if ($env:STL_DATA_DIR) { $env:STL_DATA_DIR } else { "..\stl-hackathon-2026-grid-starter" }

# On a fresh Windows, "python" can be the Microsoft Store stub, so try the py launcher first.
$py = $null
foreach ($c in @(@("py", "-3"), @("python"))) {
    try {
        $exe = $c[0]; $rest = @($c | Select-Object -Skip 1)
        & $exe @rest -c "import sys; sys.exit(sys.version_info < (3, 11))" 2>$null
        if ($LASTEXITCODE -eq 0) { $py = $c; break }
    } catch {}
}
if (-not $py) { Fail "Python 3.11 or newer is needed. Install it from https://www.python.org/downloads/ (tick 'Add python.exe to PATH') and run this script again." }

if (-not (Test-Path (Join-Path $data "val"))) {
    Fail "GRID data not found at '$data'.`nClone it next to this folder:`n  git clone https://github.com/cloud9esports/stl-hackathon-2026-grid-starter.git ..\stl-hackathon-2026-grid-starter`nor set STL_DATA_DIR to its path."
}
$env:STL_DATA_DIR = (Resolve-Path $data).Path

$venvPy = ".venv\Scripts\python.exe"
$pyExe = $py[0]; $pyArgs = @($py | Select-Object -Skip 1)
Write-Host "[1/4] Virtual environment (.venv)"
if (-not (Test-Path $venvPy)) { & $pyExe @pyArgs -m venv .venv; if ($LASTEXITCODE) { Fail "Could not create the virtual environment." } }
Write-Host "[2/4] Installing requirements (about 1-3 minutes the first time)"
& $venvPy -m pip install -q --upgrade pip
& $venvPy -m pip install -q -r requirements.txt
if ($LASTEXITCODE) { Fail "pip install failed (see the messages above)." }

Write-Host "[3/4] Building the cache, map floor plans and the model"
if ($Full) { & $venvPy -m clutchiq.build } else { & $venvPy -m clutchiq.build --limit 150 }
if ($LASTEXITCODE) { Fail "The build failed (see the messages above)." }

$inUse = $false
try { $c = New-Object System.Net.Sockets.TcpClient; $c.Connect("127.0.0.1", $Port); $inUse = $true; $c.Close() } catch {}
if ($inUse) { Fail "Port $Port is already in use (maybe ClutchIQ is already running). Stop it, or run: .\setup.ps1 -Port 8010" }

Write-Host "[4/4] Starting ClutchIQ on http://localhost:$Port  (Ctrl+C to stop)"
$env:PORT = "$Port"
& $venvPy -m clutchiq
