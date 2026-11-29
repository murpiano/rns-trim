$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.Encoding]::UTF8
$OutputEncoding=New-Object Text.UTF8Encoding($false)
$root=Split-Path $PSScriptRoot
$python=Join-Path $env:LOCALAPPDATA 'Programs\RnsCalibration\resources\python\python.exe'
$script=Join-Path $root 'calibration\navworkspace.py'
$directory=Join-Path $env:TEMP ('rns-navigation-check-'+[guid]::NewGuid().ToString('N'))
$null=New-Item -ItemType Directory -Path $directory
function Call-Worker($request,$mode){
 $payload=ConvertTo-Json -InputObject $request -Depth 12 -Compress
 $lines=$payload | & $python -X utf8 $script $directory $mode
 if($LASTEXITCODE -ne 0){throw 'Native route worker failed'}
 return ($lines -join [Environment]::NewLine) | ConvertFrom-Json
}
try{
 $doc=Call-Worker @{legacy=@()} 'read'
 $doc.routes=@(@{id='r1';name='Контрольный маршрут';deleted=$false})
 $doc.points=@(@{id='p1';name='Точка 1';route='r1';lat=60.0;lon=30.0;symbol='flag';order=1;description='Проверка описания';deleted=$false})
 $saved=Call-Worker $doc 'save'
 $loaded=Call-Worker @{legacy=@()} 'read'
 if($loaded.revision -ne 1 -or $loaded.routes[0].name -ne 'Контрольный маршрут' -or $loaded.points[0].description -ne 'Проверка описания'){throw 'Native route persistence mismatch'}
 Write-Output 'Native route persistence and UTF-8 passed.'
}finally{Remove-Item -LiteralPath $directory -Recurse -Force}
