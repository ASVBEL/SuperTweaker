<#
.SYNOPSIS
    Safe uninstaller for win-boost (SuperTweaker), PowerShell 2.0-7+.
    Restores tweaks from the baseline BEFORE removing state, so nothing stays
    modified without a way back.
.EXAMPLE
    .\uninstall.ps1            # restore tweaks, keep %USERPROFILE%\.win-boost
    .\uninstall.ps1 -Purge     # restore tweaks, then delete %USERPROFILE%\.win-boost
#>
param(
    [switch]$Purge,
    [switch]$SkipRestore,
    [switch]$DryRun,
    [switch]$Help
)

if ($Help) {
    Write-Host "Usage: .\uninstall.ps1 [-Purge] [-SkipRestore] [-DryRun]"
    Write-Host "  (no flags)    Restore tweaks from the baseline (runs win-boost.ps1 -Restore)"
    Write-Host "  -Purge        Restore first, then remove %USERPROFILE%\.win-boost state & baseline"
    Write-Host "  -SkipRestore  With -Purge: remove state without restoring (tweaks stay applied!)"
    Write-Host "  -DryRun       Show what would happen without changing anything"
    exit 0
}

function Test-SafeUserPath {
    param([string]$Target, [string]$ProfileRoot)
    if ([string]::IsNullOrEmpty($ProfileRoot) -or $ProfileRoot.Length -lt 4) {
        Write-Host "[FAIL] Invalid USERPROFILE: '$ProfileRoot'" -ForegroundColor Red
        return $false
    }
    if ([string]::IsNullOrEmpty($Target) -or $Target -eq $ProfileRoot -or $Target -match "^[A-Za-z]:\\?$") {
        Write-Host "[FAIL] Refusing unsafe path: '$Target'" -ForegroundColor Red
        return $false
    }
    if ($Target -like "*..*") {
        Write-Host "[FAIL] Refusing path containing '..': '$Target'" -ForegroundColor Red
        return $false
    }
    $sep        = [string][System.IO.Path]::DirectorySeparatorChar
    $fullTarget = [System.IO.Path]::GetFullPath($Target).TrimEnd('\').TrimEnd('/')
    $fullRoot   = [System.IO.Path]::GetFullPath($ProfileRoot).TrimEnd('\').TrimEnd('/') + $sep
    if (-not $fullTarget.StartsWith($fullRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
        Write-Host "[FAIL] Path '$fullTarget' is outside '$fullRoot'" -ForegroundColor Red
        return $false
    }
    $leaf = [System.IO.Path]::GetFileName($fullTarget)
    if ($leaf -ne ".win-boost") {
        Write-Host "[FAIL] Refusing to remove '$fullTarget': folder name must be '.win-boost'" -ForegroundColor Red
        return $false
    }
    return $true
}

function Invoke-WinBoostRestore {
    $main = Join-Path $PSScriptRootLocal "win-boost.ps1"
    if (-not [System.IO.File]::Exists($main)) {
        Write-Host "[FAIL] Cannot find $main to restore tweaks." -ForegroundColor Red
        return $false
    }
    $restoreArgs = @("-Restore")
    if ($DryRun) { $restoreArgs += "-DryRun" }
    & $main $restoreArgs | Out-Host
    if ($LASTEXITCODE -ne 0 -and $null -ne $LASTEXITCODE) {
        return $false
    }
    return $true
}

$PSScriptRootLocal = Split-Path -Parent $MyInvocation.MyCommand.Path

if ($env:WIN_BOOST_STATE_DIR) {
    $stateDir = $env:WIN_BOOST_STATE_DIR
} else {
    $stateDir = Join-Path $env:USERPROFILE ".win-boost"
}

if (-not (Test-SafeUserPath -Target $stateDir -ProfileRoot $env:USERPROFILE)) {
    exit 1
}

if (-not $Purge) {
    Write-Host "[INFO] Restoring tweaks from baseline (state kept at $stateDir; pass -Purge to remove it)." -ForegroundColor Cyan
    if (Invoke-WinBoostRestore) { exit 0 } else { exit 1 }
}

$baseline = Join-Path $stateDir "baseline.tsv"
if (-not $SkipRestore -and [System.IO.File]::Exists($baseline)) {
    Write-Host "[INFO] Restoring tweaks before purge..." -ForegroundColor Cyan
    if (-not (Invoke-WinBoostRestore)) {
        Write-Host "[FAIL] Restore failed; NOT purging $stateDir (pass -SkipRestore to force)." -ForegroundColor Red
        exit 1
    }
}

if (-not [System.IO.Directory]::Exists($stateDir)) {
    Write-Host "[SKIP] Not found: $stateDir" -ForegroundColor Yellow
    exit 0
}

if ($DryRun) {
    Write-Host "[dry-run] Remove directory '$stateDir' recursively" -ForegroundColor DarkGray
} else {
    try {
        [System.IO.Directory]::Delete($stateDir, $true)
        Write-Host "[OK] Removed $stateDir" -ForegroundColor Green
    } catch {
        Write-Host "[FAIL] Could not remove ${stateDir}: $($_.Exception.Message)" -ForegroundColor Red
        exit 1
    }
}
exit 0
