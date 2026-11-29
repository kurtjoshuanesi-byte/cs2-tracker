<#
.SYNOPSIS
    Build CS2Tracker as a SINGLE .exe file and copy it to the project root.

.PARAMETER NoCopy
    Build only; don't copy the exe to the root folder.

.EXAMPLE
    .\build_onefile.ps1
#>

param(
    [switch]$NoCopy
)

$ErrorActionPreference = "Stop"

Write-Host "============================================" -ForegroundColor Cyan
Write-Host " Building CS2Tracker (single-file exe)" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan

# 1. Kill running instances (else files are locked)
Write-Host "[1/4] Closing running CS2Tracker instances..." -ForegroundColor Yellow
Get-Process CS2Tracker -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 1

# 2. Clean old build output
Write-Host "[2/4] Cleaning previous build..." -ForegroundColor Yellow
Remove-Item -Recurse -Force "build" -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force "dist" -ErrorAction SilentlyContinue

# 3. Build onefile
Write-Host "[3/4] Running PyInstaller (--onefile)..." -ForegroundColor Yellow
& py -m PyInstaller `
    --noconsole `
    --onefile `
    --noconfirm `
    --clean `
    --name "CS2Tracker" `
    --icon "app.ico" `
    --add-data "index.html;." `
    --add-data "app.ico;." `
    desktop_app.py

if ($LASTEXITCODE -ne 0) {
    Write-Error "PyInstaller build failed (exit $LASTEXITCODE)"
    exit 1
}

$built = "dist\CS2Tracker.exe"
if (-not (Test-Path $built)) {
    Write-Error "Expected output not found: $built"
    exit 1
}

Write-Host "Built: $built ($([math]::Round((Get-Item $built).Length / 1MB, 1)) MB)" -ForegroundColor Green

# 4. Copy to project root
if (-not $NoCopy) {
    Write-Host "[4/4] Copying to project root..." -ForegroundColor Yellow
    Copy-Item $built "CS2Tracker.exe" -Force
    Write-Host "Ready: $((Get-Item 'CS2Tracker.exe').FullName)" -ForegroundColor Green
} else {
    Write-Host "[4/4] Skipped copy (NoCopy)" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "NOTE: accounts.db and backups\ must sit NEXT TO CS2Tracker.exe" -ForegroundColor Cyan
Write-Host "      (they are already in the project root, so nothing to move)." -ForegroundColor Cyan
Write-Host ""
Write-Host "Run it with:  .\CS2Tracker.exe" -ForegroundColor Cyan
