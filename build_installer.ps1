<#
.SYNOPSIS
    Build CS2 Tracker Installer using PyInstaller + Inno Setup

.DESCRIPTION
    This script builds the CS2 Tracker application into a Windows installer.
    It uses PyInstaller in --onedir mode (for DLL reliability) and Inno Setup 6.

.PARAMETER Version
    Version number for the release (default: 1.6.0)

.EXAMPLE
    .\build_installer.ps1 1.6.0
#>

param(
    [string]$Version = "1.6.0"
)

Write-Host "============================================" -ForegroundColor Cyan
Write-Host "Building CS2 Tracker Installer v$Version" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan

# 1. Clean previous builds
Write-Host "[1/4] Cleaning previous builds..." -ForegroundColor Yellow
Remove-Item -Recurse -Force "dist" -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force "build" -ErrorAction SilentlyContinue
Remove-Item "CS2Tracker_Setup_*.exe" -ErrorAction SilentlyContinue

# 2. Build with PyInstaller (--onedir mode for DLL reliability)
Write-Host "[2/4] Building with PyInstaller (--onedir)..." -ForegroundColor Yellow
$pyinstallerArgs = @(
    "--noconsole"
    "--onedir"
    "--clean"
    "--name", "CS2Tracker"
    "--icon", "app.ico"
    "--add-data", "index.html;."
    "--add-data", "app.ico;."
    "desktop_app.py"
)

& py -m PyInstaller @pyinstallerArgs

if ($LASTEXITCODE -ne 0) {
    Write-Error "ERROR: PyInstaller build failed!"
    exit 1
}

# 3. Verify build output
Write-Host "[3/4] Verifying build output..." -ForegroundColor Yellow
$exePath = "dist\CS2Tracker\CS2Tracker.exe"
if (-not (Test-Path $exePath)) {
    Write-Error "ERROR: CS2Tracker.exe not found in dist\CS2Tracker\"
    exit 1
}

# Check for critical DLLs
$dlls = Get-ChildItem "dist\CS2Tracker\python*.dll" -ErrorAction SilentlyContinue
if (-not $dlls) {
    Write-Warning "WARNING: No python*.dll found in dist\CS2Tracker\"
} else {
    Write-Host "Found DLLs: $($dlls.Name -join ', ')" -ForegroundColor Green
}

Write-Host "Build verified: $exePath exists" -ForegroundColor Green

# 4. Update version in .iss file and compile
Write-Host "[4/4] Compiling Inno Setup installer..." -ForegroundColor Yellow

# Read and update .iss file
$issContent = Get-Content "CS2Tracker.iss" -Raw
$issContent = $issContent -replace 'AppVersion=1\.6\.0', "AppVersion=$Version"
$issContent = $issContent -replace 'OutputBaseFilename=CS2Tracker_Setup_v1\.6\.0', "OutputBaseFilename=CS2Tracker_Setup_v$Version"
$issContent = $issContent -replace 'VersionInfoVersion=1\.6\.0', "VersionInfoVersion=$Version"
$issContent = $issContent -replace 'DefaultDirName=\{pf\}\\CS2 Account Tracker', "DefaultDirName={pf}\CS2 Account Tracker"
$issContent = $issContent -replace 'DefaultGroupName=CS2 Account Tracker', "DefaultGroupName=CS2 Account Tracker"
$issContent = $issContent -replace 'AppName=CS2 Account Tracker', "AppName=CS2 Account Tracker"
$issContent | Set-Content "CS2Tracker.iss"

# Find Inno Setup Compiler
$isccPaths = @(
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
    "C:\Program Files\Inno Setup 6\ISCC.exe"
    "C:\Program Files (x86)\Inno Setup 5\ISCC.exe"
    "C:\Program Files\Inno Setup 5\ISCC.exe"
)

$ISCC = $null
foreach ($path in $isccPaths) {
    if (Test-Path $path) {
        $ISCC = $path
        break
    }
}

if (-not $ISCC) {
    Write-Error "ERROR: Inno Setup Compiler (ISCC.exe) not found!"
    Write-Error "Please install Inno Setup 6 from https://jrsoftware.org/isdl.php"
    exit 1
}

Write-Host "Using Inno Setup: $ISCC" -ForegroundColor Green
& $ISCC "CS2Tracker.iss"

if ($LASTEXITCODE -ne 0) {
    Write-Error "ERROR: Inno Setup compilation failed!"
    exit 1
}

# 5. Verify installer output
Write-Host ""
Write-Host "============================================" -ForegroundColor Cyan
Write-Host "BUILD SUCCESSFUL!" -ForegroundColor Green
Write-Host "============================================" -ForegroundColor Cyan
Write-Host "Installer created: CS2Tracker_Setup_v$Version.exe" -ForegroundColor Green
Write-Host ""
Write-Host "To test: .\CS2Tracker_Setup_v$Version.exe" -ForegroundColor Yellow
Write-Host ""
Write-Host "Don't forget to:" -ForegroundColor Yellow
Write-Host "1. Upload CS2Tracker_Setup_v$Version.exe to GitHub Releases"
Write-Host "2. Tag the release as v$Version"
Write-Host "3. Generate SHA256: certutil -hashfile CS2Tracker_Setup_v$Version.exe SHA256"
Write-Host ""

Get-Item "CS2Tracker_Setup_v$Version.exe" | Select-Object Name, Length, LastWriteTime