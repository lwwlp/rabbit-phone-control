param(
    [Parameter(Mandatory = $true)][string]$InstallDir,
    [Parameter(Mandatory = $true)][string]$StagingDir,
    [Parameter(Mandatory = $true)][int]$ParentPid,
    [Parameter(Mandatory = $true)][string]$NewEntryPoint,
    [Parameter(Mandatory = $true)][string]$OldEntryPoint,
    [Parameter(Mandatory = $true)][string]$DownloadedPackage
)

$ErrorActionPreference = 'Stop'
$InstallDir = [IO.Path]::GetFullPath($InstallDir)
$StagingDir = [IO.Path]::GetFullPath($StagingDir)
$log = Join-Path $env:TEMP 'rabbit-phone-control-update.log'
function Write-UpdateLog([string]$message) {
    Add-Content -LiteralPath $log -Value ("{0:o} {1}" -f (Get-Date), $message) -Encoding UTF8
}

function Get-RelativeFileSet([string]$Root) {
    $set = [System.Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
    if (Test-Path -LiteralPath $Root -PathType Container) {
        Get-ChildItem -LiteralPath $Root -File -Recurse -Force | ForEach-Object {
            $relative = $_.FullName.Substring($Root.Length).TrimStart([char[]]@('\', '/'))
            [void]$set.Add($relative)
        }
    }
    return ,$set
}

function Copy-TreeContents([string]$Source, [string]$Destination) {
    Get-ChildItem -LiteralPath $Source -Force | ForEach-Object {
        Copy-Item -LiteralPath $_.FullName -Destination $Destination -Recurse -Force
    }
}

function Stop-InstalledAdb {
    $adb = [IO.Path]::GetFullPath((Join-Path $InstallDir '_internal\scrcpy\adb.exe'))
    $deadline = (Get-Date).AddSeconds(15)
    do {
        $running = @(Get-CimInstance Win32_Process -Filter "Name = 'adb.exe'" | Where-Object {
            $_.ExecutablePath -and [string]::Equals($_.ExecutablePath, $adb, [StringComparison]::OrdinalIgnoreCase)
        })
        foreach ($item in $running) {
            Write-UpdateLog ("Stopping installed ADB server PID " + $item.ProcessId)
            Stop-Process -Id $item.ProcessId -Force -ErrorAction Stop
        }
        if ($running.Count) { Start-Sleep -Milliseconds 300 }
    } while ($running.Count -and (Get-Date) -lt $deadline)
    if ($running.Count) { throw 'The installed ADB process did not stop.' }
}

function Restore-TreeContents([string]$Backup, [string]$Destination, $OriginalFiles) {
    # Delete files introduced by the new build, then restore the saved files.
    Get-ChildItem -LiteralPath $Destination -File -Recurse -Force | ForEach-Object {
        $relative = $_.FullName.Substring($Destination.Length).TrimStart([char[]]@('\', '/'))
        if (-not $OriginalFiles.Contains($relative)) {
            Remove-Item -LiteralPath $_.FullName -Force
        }
    }
    Copy-TreeContents -Source $Backup -Destination $Destination
}

$parent = Split-Path -Parent $InstallDir
$backup = Join-Path $parent ((Split-Path -Leaf $InstallDir) + '.rollback-' + [guid]::NewGuid().ToString('N'))
$oldEntryName = [IO.Path]::GetFileName($OldEntryPoint)
$newEntryName = [IO.Path]::GetFileName($NewEntryPoint)
$legacyEntryNames = [System.Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
[void]$legacyEntryNames.Add($oldEntryName)
if (Test-Path -LiteralPath $InstallDir -PathType Container) {
    Get-ChildItem -LiteralPath $InstallDir -File -Filter '手机控制专家*.exe' |
        ForEach-Object { [void]$legacyEntryNames.Add($_.Name) }
}
$originalFiles = $null
$updateStarted = $false
$rollbackSucceeded = $false
$newProcessId = $null

try {
    Write-UpdateLog 'Waiting for the old application process to exit.'
    $deadline = (Get-Date).AddSeconds(30)
    while ((Get-Process -Id $ParentPid -ErrorAction SilentlyContinue) -and (Get-Date) -lt $deadline) {
        Start-Sleep -Milliseconds 300
    }
    if (Get-Process -Id $ParentPid -ErrorAction SilentlyContinue) {
        throw 'The application did not close in time.'
    }
    if (-not (Test-Path -LiteralPath $InstallDir -PathType Container)) {
        throw "The existing install folder was not found: $InstallDir"
    }
    if (-not (Test-Path -LiteralPath $StagingDir -PathType Container)) {
        throw "The staged update folder was not found: $StagingDir"
    }

    foreach ($userFile in @('config.json', 'notification_history.json')) {
        $oldFile = Join-Path $InstallDir $userFile
        if (Test-Path -LiteralPath $oldFile -PathType Leaf) {
            Copy-Item -LiteralPath $oldFile -Destination (Join-Path $StagingDir $userFile) -Force
        }
    }

    $newExecutable = Join-Path $StagingDir $NewEntryPoint
    if (-not (Test-Path -LiteralPath $newExecutable -PathType Leaf)) {
        throw "The staged package does not contain $NewEntryPoint."
    }

    Stop-InstalledAdb

    # Keep the install directory itself in place. Renaming it can fail when
    # Explorer or the launching terminal holds the directory as its current path.
    New-Item -ItemType Directory -Path $backup | Out-Null
    Copy-TreeContents -Source $InstallDir -Destination $backup
    $originalFiles = Get-RelativeFileSet -Root $backup

    Write-UpdateLog 'Overlaying the new files into the existing install folder.'
    $updateStarted = $true
    Copy-TreeContents -Source $StagingDir -Destination $InstallDir

    $installedExe = Join-Path $InstallDir $NewEntryPoint
    foreach ($legacyName in $legacyEntryNames) {
        if ($legacyName -ne $newEntryName) {
            Copy-Item -LiteralPath $installedExe -Destination (Join-Path $InstallDir $legacyName) -Force
        }
    }

    Write-UpdateLog 'Starting the new application from the original install folder.'
    $process = Start-Process -FilePath $installedExe -WorkingDirectory $InstallDir -PassThru
    $newProcessId = $process.Id
    Start-Sleep -Seconds 8
    if (-not (Get-Process -Id $process.Id -ErrorAction SilentlyContinue)) {
        throw 'The new application did not remain open; rolling back.'
    }

    Remove-Item -LiteralPath $backup -Recurse -Force
    Remove-Item -LiteralPath $StagingDir -Recurse -Force
    Write-UpdateLog 'Update completed in the original install folder.'
}
catch {
    Write-UpdateLog ("Update failed: " + $_.Exception.Message)
    if ($updateStarted -and (Test-Path -LiteralPath $InstallDir -PathType Container)) {
        if ($newProcessId) {
            Get-Process -Id $newProcessId -ErrorAction SilentlyContinue |
                Stop-Process -Force -ErrorAction SilentlyContinue
        }
        try {
            Stop-InstalledAdb
            Restore-TreeContents -Backup $backup -Destination $InstallDir -OriginalFiles $originalFiles
            $rollbackSucceeded = $true
            $oldExecutable = Join-Path $InstallDir $oldEntryName
            if (Test-Path -LiteralPath $oldExecutable) {
                Start-Process -FilePath $oldExecutable -WorkingDirectory $InstallDir
            }
        }
        catch {
            Write-UpdateLog ("Rollback failed: " + $_.Exception.Message)
            throw
        }
    }
    throw
}
finally {
    if (Test-Path -LiteralPath $StagingDir) {
        try {
            Remove-Item -LiteralPath $StagingDir -Recurse -Force -ErrorAction Stop
            Write-UpdateLog 'Removed the staging folder.'
        }
        catch {
            Write-UpdateLog ("Could not remove staging folder: " + $_.Exception.Message)
        }
    }
    if (Test-Path -LiteralPath $DownloadedPackage) {
        try { Remove-Item -LiteralPath $DownloadedPackage -Force -ErrorAction Stop } catch {
            Write-UpdateLog ("Could not remove downloaded package: " + $_.Exception.Message)
        }
    }
    if (((-not $updateStarted) -or $rollbackSucceeded) -and (Test-Path -LiteralPath $backup)) {
        try { Remove-Item -LiteralPath $backup -Recurse -Force -ErrorAction Stop } catch {
            Write-UpdateLog ("Could not remove rollback folder: " + $_.Exception.Message)
        }
    }
}
