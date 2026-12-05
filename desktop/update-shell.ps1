param([switch]$Diagnostic,[switch]$RestartBackend)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$root=Split-Path $PSScriptRoot
$destination=Join-Path $env:LOCALAPPDATA 'Programs\RnsCalibration'
$exe=Join-Path $destination 'CalibrationRNS.exe'
$before=$null
try{$before=Invoke-RestMethod 'http://127.0.0.1:8765/api/live'}catch{}
if($before -and ($before.recording -or $before.logger.status -in @('recording','paused'))){throw 'Остановите запись перед обновлением приложения.'}
$beforeConnection=$null
if($before -and $before.running){
  try{$beforeConnection=(Invoke-RestMethod 'http://127.0.0.1:8765/api/live/config').connection}
  catch{throw 'Не удалось сохранить параметры подключения приборов перед обновлением.'}
  if(-not $beforeConnection){throw 'Параметры подключения приборов пусты. Обновление остановлено.'}
}
# Closing an owned Electron window also stops its child backend. Restore the work and receivers below.
Get-Process CalibrationRNS -ErrorAction SilentlyContinue | Where-Object {$_.MainWindowHandle -ne 0 -and $_.Path -eq $exe} | Stop-Process -Force
# Remove the retired duplicate fan-out shell. SerialLoom owns virtual COM routing.
Get-Process PortExtender -ErrorAction SilentlyContinue | Stop-Process -Force
$retired=@((Join-Path $destination 'PortExtender.exe'),(Join-Path $destination 'resources\app\port-extender-main.cjs'),(Join-Path $destination 'resources\app\port-extender.html'),(Join-Path $destination 'resources\app\port_extender_backend.py'),(Join-Path ([Environment]::GetFolderPath('Desktop')) 'Расширитель портов РНС.lnk'))
Remove-Item -LiteralPath $retired -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 2
if($RestartBackend){
  $listener=Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
  if($listener){
    $process=Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
    if(-not $process -or $process.Name -ne 'python.exe' -or $process.CommandLine -notmatch 'RnsCalibration.*backend\.py'){throw 'Порт 8765 занят неизвестным процессом. Служба не остановлена.'}
    Stop-Process -Id $listener.OwningProcess -Force
  }
}
foreach($name in @('main.cjs','interface-zoom.cjs','gateway.cjs','package.json','backend.py','icon.png','icon.ico')){Copy-Item -LiteralPath (Join-Path $PSScriptRoot $name) -Destination (Join-Path $destination ('resources\app\'+$name)) -Force}
foreach($folder in @('web','calibration')){
 & robocopy (Join-Path $root $folder) (Join-Path $destination ('resources\project\'+$folder)) /E /NFL /NDL /NJH /NJS /NP /XD __pycache__ | Out-Null
 if($LASTEXITCODE -gt 7){throw 'Ошибка обновления ресурсов'}
}
Copy-Item -LiteralPath (Join-Path $root 'dist\geofactor.html') -Destination (Join-Path $destination 'resources\project\dist\geofactor.html') -Force
Copy-Item -LiteralPath (Join-Path $root 'dist\geodesic.html') -Destination (Join-Path $destination 'resources\project\dist\geodesic.html') -Force
Remove-Item Env:ELECTRON_RUN_AS_NODE -ErrorAction SilentlyContinue
$arguments=if($Diagnostic){@('--remote-debugging-port=9227')}else{@()}
# A running reception continues in the same scenario; otherwise the start window asks for one.
$restore=if($beforeConnection -and $before.work.id){$before.work.id}else{$null}
if($restore){$env:RNS_RESTORE_WORK=$restore}else{Remove-Item Env:RNS_RESTORE_WORK -ErrorAction SilentlyContinue}
if($arguments.Count){Start-Process -FilePath $exe -ArgumentList $arguments}else{Start-Process -FilePath $exe}
$after=$null
$deadline=(Get-Date).AddSeconds(30)
do {Start-Sleep -Milliseconds 500;try{$after=Invoke-RestMethod 'http://127.0.0.1:8765/api/live' -TimeoutSec 2}catch{}} while(-not $after -and (Get-Date)-lt $deadline)
if(-not $after){throw 'Служба измерений не запустилась после обновления.'}
if($restore -and $restore -ne $after.work.id){
  $body=@{id=$restore}|ConvertTo-Json -Compress
  Invoke-RestMethod 'http://127.0.0.1:8765/api/works/open' -Method Post -ContentType 'application/json' -Headers @{Origin='http://127.0.0.1:8765'} -Body $body | Out-Null
  $after=Invoke-RestMethod 'http://127.0.0.1:8765/api/live'
}
if($beforeConnection -and -not $after.running){
  $body=$beforeConnection|ConvertTo-Json -Depth 12 -Compress
  Invoke-RestMethod 'http://127.0.0.1:8765/api/live/start' -Method Post -ContentType 'application/json' -Headers @{Origin='http://127.0.0.1:8765'} -Body $body | Out-Null
  $after=Invoke-RestMethod 'http://127.0.0.1:8765/api/live'
  if(-not $after.running){throw 'Не удалось восстановить приём приборов после обновления.'}
}
if($before -and $before.logger.status -ne $after.logger.status){throw 'Состояние записи изменилось'}
Write-Output ('Shell updated; recording: '+$after.logger.status+'; capture: '+$after.running+'; work: '+$after.work.name)
Get-Process CalibrationRNS | Where-Object {$_.MainWindowHandle -ne 0} | Select-Object MainWindowTitle,Responding | ConvertTo-Json -Compress
