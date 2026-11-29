$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$project=Split-Path $PSScriptRoot
$exe=Join-Path $project 'dist\desktop-win\CalibrationRNS.exe'
$active=Invoke-RestMethod 'http://127.0.0.1:8765/api/live'
Write-Output ('Existing service: running='+$active.running+'; logger='+$active.logger.status)
$p=Start-Process -FilePath $exe -ArgumentList '--remote-debugging-port=9227' -PassThru
Write-Output ('Desktop process '+$p.Id)
