<#
.SYNOPSIS
    WAL-safe SQLite online backup + ChromaDB + uploads backup and restore script.

.EXAMPLE
    # Backup to external disk
    .\scripts\backup.ps1 -BackupRoot "E:\student_assist_backups"

    # Restore from a timestamped backup directory
    .\scripts\backup.ps1 -RestoreFrom "E:\student_assist_backups\20261220_120000"
#>
[CmdletBinding()]
param(
    [string]$DataDir = "",
    [string]$BackupRoot = "",
    [string]$RestoreFrom = ""
)

$ErrorActionPreference = "Stop"
$BackendDir = Split-Path -Parent $PSScriptRoot
if (-not $DataDir) { $DataDir = Join-Path $BackendDir "data" }
if (-not $BackupRoot) { $BackupRoot = Join-Path $BackendDir "backups" }

$PythonExe = Join-Path $BackendDir ".venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) { $PythonExe = "python" }

$DbFile = Join-Path $DataDir "app.db"
$ChromaDir = Join-Path $DataDir "chroma"
$UploadsDir = Join-Path $DataDir "uploads"

if ($RestoreFrom) {
    if (-not (Test-Path $RestoreFrom)) {
        throw "Backup directory not found: $RestoreFrom"
    }
    $SrcDb = Join-Path $RestoreFrom "app.db"
    $SrcChroma = Join-Path $RestoreFrom "chroma"
    $SrcUploads = Join-Path $RestoreFrom "uploads"
    if (-not (Test-Path $SrcDb)) {
        throw "Missing app.db inside backup: $SrcDb"
    }

    New-Item -ItemType Directory -Force -Path $DataDir | Out-Null
    # Clear stale WAL/SHM files before restoring the consistent backup snapshot.
    Remove-Item -Force -ErrorAction SilentlyContinue (Join-Path $DataDir "app.db-wal")
    Remove-Item -Force -ErrorAction SilentlyContinue (Join-Path $DataDir "app.db-shm")
    Copy-Item -Force $SrcDb $DbFile

    if (Test-Path $SrcChroma) {
        if (Test-Path $ChromaDir) { Remove-Item -Recurse -Force $ChromaDir }
        Copy-Item -Recurse -Force $SrcChroma $ChromaDir
    }
    if (Test-Path $SrcUploads) {
        if (Test-Path $UploadsDir) { Remove-Item -Recurse -Force $UploadsDir }
        Copy-Item -Recurse -Force $SrcUploads $UploadsDir
    }

    Write-Host "RESTORE COMPLETE from $RestoreFrom -> $DataDir"
    exit 0
}

# Backup mode (WAL-safe sqlite3.Connection.backup())
$Timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$Dest = Join-Path $BackupRoot $Timestamp
New-Item -ItemType Directory -Force -Path $Dest | Out-Null

if (Test-Path $DbFile) {
    $DestDb = Join-Path $Dest "app.db"
    $pyCode = @"
import sqlite3, sys
src = sqlite3.connect(sys.argv[1])
dst = sqlite3.connect(sys.argv[2])
try:
    with dst:
        src.backup(dst)
finally:
    dst.close()
    src.close()
"@
    & $PythonExe -c $pyCode $DbFile $DestDb
    if ($LASTEXITCODE -ne 0) { throw "SQLite online backup failed." }
} else {
    Write-Warning "SQLite DB not found at $DbFile; skipping DB copy."
}

if (Test-Path $ChromaDir) {
    Copy-Item -Recurse -Force $ChromaDir (Join-Path $Dest "chroma")
}
if (Test-Path $UploadsDir) {
    Copy-Item -Recurse -Force $UploadsDir (Join-Path $Dest "uploads")
}

Write-Host "BACKUP COMPLETE: $Dest"
exit 0
