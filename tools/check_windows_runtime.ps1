$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$project=Split-Path $PSScriptRoot
& (Join-Path $project 'dist\desktop-win\resources\python\python.exe') -c 'import serial, geographiclib, pyproj; print(serial.VERSION, geographiclib.__version__, pyproj.__version__)'
if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
