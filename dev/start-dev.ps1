<#
.SYNOPSIS
  b2stacker aus dem Quellcode als Dev-Instanz starten – neben dem installierten Release, ohne sich zu stören.

.DESCRIPTION
  Die Dev-Instanz hat eigenen Port (18775, außerhalb 8765–8785, die das Release und seine MCP-Brücke absuchen),
  eigene Einstellungen (%LOCALAPPDATA%\b2stacker-dev\settings.json), eigenes Arbeitsverzeichnis (G:\b2stackerdev),
  eigenen WebView-Speicher, keinen Update-Check und „DEV“ im Fenstertitel. PixInsight ist dasselbe wie beim Release.

  Claude spricht über den MCP-Server „b2stacker-dev“ aus .mcp.json mit dieser Instanz (startet sie bei Bedarf selbst).

.EXAMPLE
  .\dev\start-dev.ps1              # Programmfenster (Quellcode)
  .\dev\start-dev.ps1 -Headless    # nur Server, Oberfläche unter http://127.0.0.1:18775/
  .\dev\start-dev.ps1 -Restart     # nach Codeänderungen: beenden und neu starten
  .\dev\start-dev.ps1 -Stop
#>
param(
    [switch]$Headless,
    [switch]$Stop,
    [switch]$Restart,
    [int]$Port = 18775,
    [string]$Workdir = "G:\b2stackerdev"
)
# Nicht "Stop": PowerShell 5.1 macht aus jeder stderr-Zeile nativer Programme (pip-Warnungen, py) einen Abbruch.
# Fehler werden über $LASTEXITCODE geprüft; Cmdlets bekommen -ErrorAction Stop.
$ErrorActionPreference = "Continue"
$repo = Split-Path -Parent $PSScriptRoot
$py = Join-Path $repo ".venv\Scripts\python.exe"
$pyw = Join-Path $repo ".venv\Scripts\pythonw.exe"
$url = "http://127.0.0.1:$Port/"
$settingsDir = Join-Path $env:LOCALAPPDATA "b2stacker-dev"
$settings = Join-Path $settingsDir "settings.json"

function Test-DevApp {
    try { return (Invoke-RestMethod -Uri ($url + "api/ping") -TimeoutSec 2 -ErrorAction Stop).app -eq "b2stacker" } catch { return $false }
}

function Stop-DevApp {
    if (-not (Test-DevApp)) { Write-Host "Dev-Instanz läuft nicht."; return }
    try {
        Invoke-RestMethod -Method Post -Uri ($url + "api/quit") -Headers @{ "X-Astrostack" = "1" } -TimeoutSec 10 -ErrorAction Stop | Out-Null
    } catch { }
    for ($i = 0; $i -lt 40 -and (Test-DevApp); $i++) { Start-Sleep -Milliseconds 250 }
    if (Test-DevApp) { throw "Dev-Instanz reagiert nicht auf Beenden ($url)." }
    Write-Host "Dev-Instanz beendet."
}

if ($Stop) { Stop-DevApp; return }
if ($Restart) { Stop-DevApp }

if (-not (Test-Path $py)) {
    Write-Host "Lege .venv an und installiere b2stacker mit Entwicklungs-Abhängigkeiten ..."
    & py -m venv (Join-Path $repo ".venv")
    if ($LASTEXITCODE) { throw "venv fehlgeschlagen" }
    & $py -m pip install -q -e "$repo[dev]"
    if ($LASTEXITCODE) { throw "Installation fehlgeschlagen." }
}

if (-not (Test-Path $settings)) {
    New-Item -ItemType Directory -Force $settingsDir | Out-Null
    New-Item -ItemType Directory -Force $Workdir | Out-Null
    # Nur das Nötige; alles andere sind die Standardwerte (PixInsight wird automatisch gefunden).
    $json = @{ workdir = $Workdir; open_results = $false } | ConvertTo-Json
    [IO.File]::WriteAllText($settings, $json, (New-Object Text.UTF8Encoding($false)))   # ohne BOM
    Write-Host "Einstellungen der Dev-Instanz angelegt: $settings (Arbeitsverzeichnis $Workdir)"
}

if (Test-DevApp) { Write-Host "Dev-Instanz läuft bereits: $url"; return }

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
if (-not (Test-DevApp)) { throw "Dev-Instanz antwortet nicht unter $url (Protokoll: $Workdir\logs\b2stacker.log)." }
Write-Host "Dev-Instanz läuft: $url  (Quellcode $repo, Arbeitsverzeichnis $Workdir)"
