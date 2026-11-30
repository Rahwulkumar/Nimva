$ErrorActionPreference = 'Stop'
$target = Join-Path $PSScriptRoot 'dist\Nimva\Nimva.exe'
if (-not (Test-Path -LiteralPath $target -PathType Leaf)) { throw 'Build Nimva first by running Build-Exe.bat.' }
$shell = New-Object -ComObject WScript.Shell
$desktop = [Environment]::GetFolderPath('DesktopDirectory')
if (-not $desktop -or -not (Test-Path -LiteralPath $desktop)) { throw 'Desktop folder was not found.' }
$path = Join-Path $desktop 'Nimva.lnk'
if (Test-Path -LiteralPath $path) { throw 'Nimva.lnk already exists on your desktop; no shortcut was overwritten.' }
$link = $shell.CreateShortcut($path)
$link.TargetPath = $target
$link.WorkingDirectory = Split-Path -Parent $target
$link.IconLocation = "$target,0"
$link.Description = 'Nimva local voice dictation'
$link.Save()
Write-Host "Desktop shortcut created: $path"
