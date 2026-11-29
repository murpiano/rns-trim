$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$root=Split-Path $PSScriptRoot
$installed=Join-Path $env:LOCALAPPDATA 'Programs\RnsCalibration'
if(-not (Test-Path (Join-Path $installed 'CalibrationRNS.exe'))){throw 'Сначала установите приложение через desktop/install.ps1'}
& robocopy (Join-Path $root 'web') (Join-Path $installed 'resources\project\web') /E /NFL /NDL /NJH /NJS /NP | Out-Null
if($LASTEXITCODE -gt 7){throw 'Не удалось обновить интерфейс'}
Copy-Item -LiteralPath (Join-Path $root 'dist\geofactor.html') -Destination (Join-Path $installed 'resources\project\dist\geofactor.html') -Force
Copy-Item -LiteralPath (Join-Path $root 'dist\geodesic.html') -Destination (Join-Path $installed 'resources\project\dist\geodesic.html') -Force
$before=Invoke-RestMethod 'http://127.0.0.1:8765/api/live'
$window=Get-Process CalibrationRNS -ErrorAction SilentlyContinue | Where-Object {$_.MainWindowHandle -ne 0} | Select-Object -First 1
if($window){
 $shell=New-Object -ComObject WScript.Shell
 if($shell.AppActivate($window.Id)){$shell.SendKeys('^r');Start-Sleep -Seconds 2}
}
$after=Invoke-RestMethod 'http://127.0.0.1:8765/api/live'
if($before.logger.id -ne $after.logger.id -or $before.logger.status -ne $after.logger.status){throw 'Состояние записи изменилось'}
Write-Output ('Interface updated; recording retained: '+$after.logger.status)
Get-Process CalibrationRNS | Where-Object {$_.MainWindowHandle -ne 0} | Select-Object MainWindowTitle,Responding | ConvertTo-Json -Compress
