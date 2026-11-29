$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$project=Split-Path $PSScriptRoot
$source=Join-Path $project 'dist\desktop-win'
$destination=Join-Path $env:LOCALAPPDATA 'Programs\RnsCalibration'
New-Item -ItemType Directory -Force -Path $destination | Out-Null
& robocopy $source $destination /E /NFL /NDL /NJH /NJS /NP | Out-Null
if($LASTEXITCODE -gt 7){throw 'Ошибка копирования приложения: '+$LASTEXITCODE}
$retired=@((Join-Path $destination 'PortExtender.exe'),(Join-Path $destination 'resources\app\port-extender-main.cjs'),(Join-Path $destination 'resources\app\port-extender.html'),(Join-Path $destination 'resources\app\port_extender_backend.py'),(Join-Path ([Environment]::GetFolderPath('Desktop')) 'Расширитель портов РНС.lnk'))
Remove-Item -LiteralPath $retired -Force -ErrorAction SilentlyContinue
$shortcut=Join-Path ([Environment]::GetFolderPath('Desktop')) 'Калибровка РНС.lnk'
$shell=New-Object -ComObject WScript.Shell
$link=$shell.CreateShortcut($shortcut);$link.TargetPath=Join-Path $destination 'CalibrationRNS.exe';$link.WorkingDirectory=$destination;$link.IconLocation=Join-Path $destination 'resources\app\icon.ico';$link.Save()
Write-Output $destination

# Remove only the malformed shortcut produced by a prior ANSI read of this installer.
$oldName=[Text.Encoding]::GetEncoding(1251).GetString([Text.Encoding]::UTF8.GetBytes('Калибровка РНС'))+'.lnk'
$oldPath=Join-Path ([Environment]::GetFolderPath('Desktop')) $oldName
if(($oldPath -ne $shortcut) -and (Test-Path -LiteralPath $oldPath)){
 $oldLink=$shell.CreateShortcut($oldPath)
 if($oldLink.TargetPath -eq $link.TargetPath){Remove-Item -LiteralPath $oldPath}
}
