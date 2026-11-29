$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$root=Split-Path $PSScriptRoot
$python=Join-Path $root 'dist\desktop-win\resources\python\python.exe'
$entry=Join-Path $root 'desktop\backend.py'
$data=Join-Path $env:TEMP ('rns-native-check-'+[guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $data | Out-Null
$p=Start-Process -FilePath $python -ArgumentList @($entry,$root,$data,'18765') -RedirectStandardError (Join-Path $data 'stderr.log') -RedirectStandardOutput (Join-Path $data 'stdout.log') -PassThru -WindowStyle Hidden
try{
 $ready=$false
 for($i=0;$i -lt 60;$i++){
  try{$works=Invoke-RestMethod 'http://127.0.0.1:18765/api/works';$ready=$true;break}catch{Start-Sleep -Milliseconds 200}
 }
 if(-not $ready){Get-Content (Join-Path $data 'stderr.log');throw 'Native backend did not start'}
 $page=Invoke-WebRequest 'http://127.0.0.1:18765/' -UseBasicParsing
 $calc=Invoke-WebRequest 'http://127.0.0.1:18765/calculator' -UseBasicParsing
 Write-Output ('Native backend: works='+$works.works.Count+'; main='+$page.StatusCode+'; calculator='+$calc.StatusCode)
}finally{if(-not $p.HasExited){Stop-Process -Id $p.Id -Force}}
