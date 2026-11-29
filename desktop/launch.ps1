param([Parameter(Mandatory=$true)][string]$Executable)
$ErrorActionPreference='Stop'
Remove-Item Env:ELECTRON_RUN_AS_NODE -ErrorAction SilentlyContinue
$installed=Join-Path $env:LOCALAPPDATA 'Programs\RnsCalibration\CalibrationRNS.exe'
if(Test-Path -LiteralPath $installed){$Executable=$installed}
if(-not (Test-Path -LiteralPath $Executable)){throw 'Сборка приложения не найдена: '+$Executable}
Start-Process -FilePath $Executable
