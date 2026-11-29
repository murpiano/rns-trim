$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$exe=Join-Path $env:LOCALAPPDATA 'Programs\RnsCalibration\CalibrationRNS.exe'
Write-Output ('ELECTRON_RUN_AS_NODE='+$env:ELECTRON_RUN_AS_NODE)
Remove-Item Env:ELECTRON_RUN_AS_NODE -ErrorAction SilentlyContinue
$p=Start-Process -FilePath $exe -ArgumentList '--remote-debugging-port=9227','--enable-logging' -RedirectStandardError "$env:TEMP\rns-desktop-stderr.log" -RedirectStandardOutput "$env:TEMP\rns-desktop-stdout.log" -PassThru
Start-Sleep -Seconds 4
$p.Refresh()
if($p.HasExited){Write-Output ('Exit='+$p.ExitCode);Get-Content "$env:TEMP\rns-desktop-stderr.log" -ErrorAction SilentlyContinue}else{Write-Output ('Process='+$p.Id)}
