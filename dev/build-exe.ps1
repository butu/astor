<#
.SYNOPSIS
  b2stacker.exe lokal bauen wie die CI und mit echtem PixInsight prüfen – bevor etwas auf main geht.

.DESCRIPTION
  1. eigene Build-Umgebung .venv-build (ohne pytest: der astropy-Hook von PyInstaller scheitert sonst, siehe
     .github/workflows/build-exe.yml) – die Dev-Umgebung .venv bleibt unberührt
  2. pyinstaller packaging/astrostack.spec  →  dist\b2stacker.exe
  3. b2stacker.exe _selftest (Ressourcen, Bibliotheken – wie in der CI)
  4. echter Selbsttest mit PixInsight über MCP → App → WBPP, Start aus System32, Port 18776, eigenes
     Arbeitsverzeichnis (dev\mcp_selftest.py). Das installierte Release bleibt unberührt.

.EXAMPLE
  .\dev\build-exe.ps1              # bauen + beide Prüfungen (ca. 5–15 min)
  .\dev\build-exe.ps1 -SkipBuild   # vorhandene dist\b2stacker.exe nur prüfen
#>
param(
    [switch]$SkipBuild,
    [switch]$SkipRealPi,
    [int]$Port = 18776
)
# Nicht "Stop": PowerShell 5.1 macht aus jeder stderr-Zeile nativer Programme (pip-Warnungen, py) einen Abbruch.
# Fehler werden über $LASTEXITCODE geprüft; Cmdlets bekommen -ErrorAction Stop.
$ErrorActionPreference = "Continue"
$repo = Split-Path -Parent $PSScriptRoot
$bpy = Join-Path $repo ".venv-build\Scripts\python.exe"
$dpy = Join-Path $repo ".venv\Scripts\python.exe"
$exe = Join-Path $repo "dist\b2stacker.exe"
Set-Location $repo

if (-not $SkipBuild) {
    if (-not (Test-Path $bpy)) {
        # CI baut mit 3.12; die nächstliegende installierte Version nehmen (PyInstaller-Hooks sind dort erprobt)
        $ver = @("3.12", "3.13") | Where-Object { cmd /c "py -$_ -c pass >nul 2>nul"; $LASTEXITCODE -eq 0 } | Select-Object -First 1
        Write-Host "Lege .venv-build an (Python $(if ($ver) { $ver } else { 'Standard' })) ..."
        if ($ver) { & py "-$ver" -m venv (Join-Path $repo ".venv-build") } else { & py -m venv (Join-Path $repo ".venv-build") }
        if ($LASTEXITCODE) { throw "venv fehlgeschlagen" }
    }
    Write-Host "Installiere b2stacker + PyInstaller in .venv-build ..."
    & $bpy -m pip install -q --upgrade pip
    & $bpy -m pip install -q -e . pyinstaller
    if ($LASTEXITCODE) { throw "Installation fehlgeschlagen" }
    cmd /c "`"$bpy`" -m pip uninstall -y -q pytest pytest-timeout >nul 2>nul"   # wie CI (astropy-Hook)
    Write-Host "Baue dist\b2stacker.exe ..."
    $t = Get-Date
    & $bpy -m PyInstaller packaging/astrostack.spec --noconfirm --log-level WARN
    if ($LASTEXITCODE -or -not (Test-Path $exe)) { throw "PyInstaller fehlgeschlagen" }
    Write-Host ("Gebaut in {0:n0} s: {1} ({2:n0} MB)" -f ((Get-Date) - $t).TotalSeconds, $exe, ((Get-Item $exe).Length / 1MB))
}
if (-not (Test-Path $exe)) { throw "dist\b2stacker.exe fehlt – ohne -SkipBuild aufrufen." }

Write-Host "`n== b2stacker.exe _selftest"
$out = Join-Path $env:TEMP "b2stacker-exe-selftest.txt"
$p = Start-Process $exe -ArgumentList "_selftest" -Wait -PassThru -NoNewWindow -RedirectStandardOutput $out
Get-Content $out
if ($p.ExitCode -ne 0) { throw "exe-Selbsttest (_selftest) fehlgeschlagen" }

if (-not $SkipRealPi) {
    Write-Host "`n== Selbsttest mit echtem PixInsight (exe, MCP, Start aus System32)"
    $env:PYTHONIOENCODING = "utf-8"
    & $dpy (Join-Path $repo "dev\mcp_selftest.py") --exe $exe --port $Port
    if ($LASTEXITCODE) { throw "Selbsttest der exe mit PixInsight fehlgeschlagen" }
}
Write-Host "`nexe in Ordnung: $exe"
