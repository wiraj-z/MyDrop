# Run beside MyDrop.exe or pass -Source with its path.
param([string] $Source = (Join-Path $PSScriptRoot 'MyDrop.exe'))
$ErrorActionPreference = 'Stop'
$BinDir = Join-Path $env:LOCALAPPDATA 'Programs\MyDrop'
$Destination = Join-Path $BinDir 'mydrop.exe'
$Executable = (Resolve-Path -LiteralPath $Source).Path
if (Test-Path -LiteralPath $Destination) {
    throw "An installation already exists at $Destination. No files changed."
}
[System.IO.Directory]::CreateDirectory($BinDir) | Out-Null
$Notices = Join-Path (Split-Path -Parent $Executable) 'MyDrop-NOTICES.txt'
$InstalledNotices = Join-Path $BinDir 'MyDrop-NOTICES.txt'
if ((Get-Item -LiteralPath $Notices).Length -eq 0) {
    throw "Empty third-party notices. Extract the complete ZIP first."
}
[System.IO.File]::Copy($Notices, $InstalledNotices, $false)
try {
    [System.IO.File]::Copy($Executable, $Destination, $false)
} catch {
    [System.IO.File]::Delete($InstalledNotices)
    throw
}
$UserPath = [Environment]::GetEnvironmentVariable('Path', 'User')
if (($UserPath -split ';') -notcontains $BinDir) {
    $NewPath = (@($UserPath, $BinDir) | Where-Object { $_ }) -join ';'
    [Environment]::SetEnvironmentVariable('Path', $NewPath, 'User')
}
$env:Path += ";$BinDir"
Write-Output "Installed $Destination. Open a new terminal to use mydrop."
