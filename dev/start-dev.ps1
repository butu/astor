<#
.SYNOPSIS
  Start Astor from source as a dev instance – next to the installed release, without interfering.

.DESCRIPTION
  The dev instance has its own port (18775, outside 8765–8785, which the release and its MCP bridge search),
  own settings (%LOCALAPPDATA%\b2stacker-dev\settings.json), own working directory (G:\b2stackerdev),
  own WebView storage, no update check and "DEV" in the window title. PixInsight is the same as for the release.

  Claude talks to this instance through the MCP server "b2stacker-dev" from .mcp.json (it starts the instance if needed).

.EXAMPLE
  .\dev\start-dev.ps1              # program window (source)
  .\dev\start-dev.ps1 -Headless    # server only, UI at http://127.0.0.1:18775/
  .\dev\start-dev.ps1 -Restart     # after code changes: stop and start again
  .\dev\start-dev.ps1 -Stop
#>
param(
    [switch]$Headless,
    [switch]$Stop,
    [switch]$Restart,
    [int]$Port = 18775,
    [string]$Workdir = "G:\b2stackerdev"
)
# Not "Stop": PowerShell 5.1 turns every stderr line of native programs (pip warnings, py) into an abort.
# Errors are checked via $LASTEXITCODE; cmdlets get -ErrorAction Stop.
$ErrorActionPreference = "Continue"
$repo = Split-Path -Parent $PSScriptRoot
$py = Join-Path $repo ".venv\Scripts\python.exe"
$pyw = Join-Path $repo ".venv\Scripts\pythonw.exe"
$url = "http://127.0.0.1:$Port/"
$settingsDir = Join-Path $env:LOCALAPPDATA "b2stacker-dev"
$settings = Join-Path $settingsDir "settings.json"

function Test-DevApp {
    try { return (Invoke-RestMethod -Uri ($url + "api/ping") -TimeoutSec 2 -ErrorAction Stop).app -in @("astor", "b2stacker") } catch { return $false }
}

function Stop-DevApp {
    if (-not (Test-DevApp)) { Write-Host "Dev instance is not running."; return }
    try {
        Invoke-RestMethod -Method Post -Uri ($url + "api/quit") -Headers @{ "X-Astrostack" = "1" } -TimeoutSec 10 -ErrorAction Stop | Out-Null
    } catch { }
    for ($i = 0; $i -lt 40 -and (Test-DevApp); $i++) { Start-Sleep -Milliseconds 250 }
    if (Test-DevApp) { throw "Dev instance does not respond to quit ($url)." }
    Write-Host "Dev instance stopped."
}

if ($Stop) { Stop-DevApp; return }
if ($Restart) { Stop-DevApp }

if (-not (Test-Path $py)) {
    Write-Host "Creating .venv and installing Astor with development dependencies ..."
    & py -m venv (Join-Path $repo ".venv")
    if ($LASTEXITCODE) { throw "venv failed" }
    & $py -m pip install -q -e "$repo[dev]"
    if ($LASTEXITCODE) { throw "Installation failed." }
}

if (-not (Test-Path $settings)) {
    New-Item -ItemType Directory -Force $settingsDir | Out-Null
    New-Item -ItemType Directory -Force $Workdir | Out-Null
    # Only what is needed; everything else uses the defaults (PixInsight is found automatically).
    $json = @{ workdir = $Workdir; open_results = $false } | ConvertTo-Json
    [IO.File]::WriteAllText($settings, $json, (New-Object Text.UTF8Encoding($false)))   # without BOM
    Write-Host "Created dev instance settings: $settings (working directory $Workdir)"
}

if (Test-DevApp) { Write-Host "Dev instance already running: $url"; return }

$env:ASTROSTACK_SETTINGS = $settings
$env:B2_PORT = "$Port"
$env:B2_NO_UPDATE_CHECK = "1"
if ($Headless) {
    Start-Process -FilePath $py -ArgumentList @("-m", "astrostack", "web", "--no-browser", "--port", "$Port") `
        -WorkingDirectory $repo -WindowStyle Hidden
} else {
    Start-Process -FilePath $pyw -ArgumentList @("-m", "astrostack") -WorkingDirectory $repo
}
for ($i = 0; $i -lt 120 -and -not (Test-DevApp); $i++) { Start-Sleep -Milliseconds 500 }
if (-not (Test-DevApp)) { throw "Dev instance does not answer at $url (log: $Workdir\logs\b2stacker.log)." }
Write-Host "Dev instance running: $url  (source $repo, working directory $Workdir)"
