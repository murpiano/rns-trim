[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
Get-Process CalibrationRNS -ErrorAction SilentlyContinue | Select-Object Id,MainWindowTitle,Responding,Path | ConvertTo-Json -Compress
Get-ChildItem "$env:APPDATA\rns-calibration-desktop" -ErrorAction SilentlyContinue | Select-Object Name,Length | ConvertTo-Json -Compress
