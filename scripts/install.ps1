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
[System.IO.File]::Copy($Executable, $Destination, $false)
$UserPath = [Environment]::GetEnvironmentVariable('Path', 'User')
if (($UserPath -split ';') -notcontains $BinDir) {
    $NewPath = (@($UserPath, $BinDir) | Where-Object { $_ }) -join ';'
    [Environment]::SetEnvironmentVariable('Path', $NewPath, 'User')
}
$env:Path += ";$BinDir"
Write-Output "Installed $Destination. Open a new terminal to use mydrop."
