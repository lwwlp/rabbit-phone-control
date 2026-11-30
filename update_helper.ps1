param(
    [Parameter(Mandatory = $true)][string]$InstallDir,
    [Parameter(Mandatory = $true)][string]$StagingDir,
    [Parameter(Mandatory = $true)][int]$ParentPid,
    [Parameter(Mandatory = $true)][string]$NewEntryPoint,
    [Parameter(Mandatory = $true)][string]$OldEntryPoint,
    [Parameter(Mandatory = $true)][string]$DownloadedPackage
)

$ErrorActionPreference = 'Stop'
$log = Join-Path $env:TEMP 'rabbit-phone-control-update.log'
function Write-UpdateLog([string]$message) {
    Add-Content -LiteralPath $log -Value ("{0:o} {1}" -f (Get-Date), $message) -Encoding UTF8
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
$movedOld = $false
$movedNew = $false

try {
    Write-UpdateLog 'Waiting for the old application process to exit.'
    $deadline = (Get-Date).AddSeconds(30)
    while ((Get-Process -Id $ParentPid -ErrorAction SilentlyContinue) -and (Get-Date) -lt $deadline) {
        Start-Sleep -Milliseconds 300
    }
    if (Get-Process -Id $ParentPid -ErrorAction SilentlyContinue) {
        throw 'The application did not close in time.'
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

    Move-Item -LiteralPath $InstallDir -Destination $backup
    $movedOld = $true
    Move-Item -LiteralPath $StagingDir -Destination $InstallDir
    $movedNew = $true

    $installedExe = Join-Path $InstallDir $NewEntryPoint
    # Refresh every prior version-named executable alias so old shortcuts keep
    # launching the newest build after repeated in-place updates.
    foreach ($legacyName in $legacyEntryNames) {
        if ($legacyName -ne $newEntryName) {
            Copy-Item -LiteralPath $installedExe -Destination (Join-Path $InstallDir $legacyName) -Force
        }
    }

    Write-UpdateLog 'Starting the new application.'
    $process = Start-Process -FilePath $installedExe -WorkingDirectory $InstallDir -PassThru
    Start-Sleep -Seconds 8
    if (-not (Get-Process -Id $process.Id -ErrorAction SilentlyContinue)) {
        throw 'The new application did not remain open; rolling back.'
    }

    Remove-Item -LiteralPath $backup -Recurse -Force
    Write-UpdateLog 'Update completed.'
}
catch {
    Write-UpdateLog ("Update failed: " + $_.Exception.Message)
    if ($movedNew -and (Test-Path -LiteralPath $InstallDir)) {
        Get-Process -Name ([IO.Path]::GetFileNameWithoutExtension($newEntryName)) -ErrorAction SilentlyContinue |
            Stop-Process -Force -ErrorAction SilentlyContinue
        Remove-Item -LiteralPath $InstallDir -Recurse -Force
    }
    if ($movedOld -and (Test-Path -LiteralPath $backup)) {
        Move-Item -LiteralPath $backup -Destination $InstallDir
        $oldExecutable = Join-Path $InstallDir $oldEntryName
        if (Test-Path -LiteralPath $oldExecutable) {
            Start-Process -FilePath $oldExecutable -WorkingDirectory $InstallDir
        }
    }
    if (Test-Path -LiteralPath $StagingDir) {
        Remove-Item -LiteralPath $StagingDir -Recurse -Force
    }
    throw
}
finally {
    if (Test-Path -LiteralPath $DownloadedPackage) {
        Remove-Item -LiteralPath $DownloadedPackage -Force
    }
}
