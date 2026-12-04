<#
.SYNOPSIS
  Build b2stacker.exe locally like CI and check it with the real PixInsight – before anything goes to main.

.DESCRIPTION
  1. own build environment .venv-build (without pytest: PyInstaller's astropy hook fails otherwise, see
     .github/workflows/build-exe.yml) – the dev environment .venv stays untouched
  2. pyinstaller packaging/astrostack.spec  →  dist\b2stacker.exe
  3. b2stacker.exe _selftest (resources, libraries – as in CI)
  4. real self-test with PixInsight via MCP → app → WBPP, started from System32, port 18776, own
     working directory (dev\mcp_selftest.py). The installed release stays untouched.

.EXAMPLE
  .\dev\build-exe.ps1              # build + both checks (about 5–15 min)
  .\dev\build-exe.ps1 -SkipBuild   # only check an existing dist\b2stacker.exe
#>
param(
    [switch]$SkipBuild,
    [switch]$SkipRealPi,
    [int]$Port = 18776
)
# Not "Stop": PowerShell 5.1 turns every stderr line of native programs (pip warnings, py) into an abort.
# Errors are checked via $LASTEXITCODE; cmdlets get -ErrorAction Stop.
$ErrorActionPreference = "Continue"
$repo = Split-Path -Parent $PSScriptRoot
$bpy = Join-Path $repo ".venv-build\Scripts\python.exe"
$dpy = Join-Path $repo ".venv\Scripts\python.exe"
$exe = Join-Path $repo "dist\b2stacker.exe"
Set-Location $repo

if (-not $SkipBuild) {
    if (-not (Test-Path $bpy)) {
        # CI builds with 3.12; take the closest installed version (PyInstaller hooks are proven there)
        $ver = @("3.12", "3.13") | Where-Object { cmd /c "py -$_ -c pass >nul 2>nul"; $LASTEXITCODE -eq 0 } | Select-Object -First 1
        Write-Host "Creating .venv-build (Python $(if ($ver) { $ver } else { 'default' })) ..."
        if ($ver) { & py "-$ver" -m venv (Join-Path $repo ".venv-build") } else { & py -m venv (Join-Path $repo ".venv-build") }
        if ($LASTEXITCODE) { throw "venv failed" }
    }
    Write-Host "Installing b2stacker + PyInstaller into .venv-build ..."
    & $bpy -m pip install -q --upgrade pip
    & $bpy -m pip install -q -e . pyinstaller
    if ($LASTEXITCODE) { throw "Installation failed" }
    cmd /c "`"$bpy`" -m pip uninstall -y -q pytest pytest-timeout >nul 2>nul"   # like CI (astropy hook)
    Write-Host "Building dist\b2stacker.exe ..."
    $t = Get-Date
    & $bpy -m PyInstaller packaging/astrostack.spec --noconfirm --log-level WARN
    if ($LASTEXITCODE -or -not (Test-Path $exe)) { throw "PyInstaller failed" }
    Write-Host ("Built in {0:n0} s: {1} ({2:n0} MB)" -f ((Get-Date) - $t).TotalSeconds, $exe, ((Get-Item $exe).Length / 1MB))
}
if (-not (Test-Path $exe)) { throw "dist\b2stacker.exe is missing – call without -SkipBuild." }

Write-Host "`n== b2stacker.exe _selftest"
$out = Join-Path $env:TEMP "b2stacker-exe-selftest.txt"
$p = Start-Process $exe -ArgumentList "_selftest" -Wait -PassThru -NoNewWindow -RedirectStandardOutput $out
Get-Content $out
if ($p.ExitCode -ne 0) { throw "exe self-test (_selftest) failed" }

if (-not $SkipRealPi) {
    Write-Host "`n== Self-test with the real PixInsight (exe, MCP, start from System32)"
    $env:PYTHONIOENCODING = "utf-8"
    & $dpy (Join-Path $repo "dev\mcp_selftest.py") --exe $exe --port $Port
    if ($LASTEXITCODE) { throw "Self-test of the exe with PixInsight failed" }
}
Write-Host "`nexe OK: $exe"
