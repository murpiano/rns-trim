$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$root=Split-Path $PSScriptRoot
$before=Invoke-RestMethod 'http://127.0.0.1:8765/api/live'
$exe=Join-Path $env:LOCALAPPDATA 'Programs\RnsCalibration\CalibrationRNS.exe'
# Only our verified frontend is restarted. Its external measurement service is untouched.
Get-Process CalibrationRNS -ErrorAction SilentlyContinue | Where-Object {$_.MainWindowHandle -ne 0 -and $_.Path -eq $exe} | Stop-Process -Force
& (Join-Path $root 'desktop\install.ps1')
Remove-Item Env:ELECTRON_RUN_AS_NODE -ErrorAction SilentlyContinue
$p=Start-Process -FilePath $exe -PassThru
Start-Sleep -Seconds 3
$after=Invoke-RestMethod 'http://127.0.0.1:8765/api/live'
if($before.logger.id -ne $after.logger.id -or $before.logger.status -ne $after.logger.status){throw 'Recording state changed during frontend restart'}
Write-Output ('Recording retained: '+$after.logger.status)
Get-Process CalibrationRNS | Where-Object {$_.MainWindowHandle -ne 0} | Select-Object Id,MainWindowTitle,Responding | ConvertTo-Json -Compress
$shortcut=Join-Path ([Environment]::GetFolderPath('Desktop')) 'Калибровка РНС.lnk'
Write-Output ('Desktop shortcut: '+(Test-Path -LiteralPath $shortcut))
