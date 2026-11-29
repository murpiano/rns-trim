param(
    [ValidateSet('list','read')][string]$Action = 'list',
    [string]$Port,
    [int]$Baud = 4800,
    [int]$Bits = 8,
    [ValidateSet('N','E','O')][string]$Parity = 'N',
    [ValidateSet('1','2')][string]$Stop = '1'
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
function Send-Json($Value) { [Console]::WriteLine(($Value | ConvertTo-Json -Compress -Depth 4)) }
if ($Action -eq 'list') {
    $descriptions = @{}
    Get-CimInstance Win32_SerialPort -ErrorAction SilentlyContinue | ForEach-Object { $descriptions[$_.DeviceID] = $_.Name }
    $items = @([System.IO.Ports.SerialPort]::GetPortNames() | Sort-Object | ForEach-Object {
        @{ name = $_; description = $descriptions[$_]; transport = 'Windows' }
    })
    Send-Json @{ ports = $items }
    exit 0
}
$serial = $null
try {
    $parityValue = @{N='None';E='Even';O='Odd'}[$Parity]
    $stopValue = if ($Stop -eq '2') { 'Two' } else { 'One' }
    $serial = New-Object System.IO.Ports.SerialPort($Port, $Baud, [System.IO.Ports.Parity]::$parityValue, $Bits, [System.IO.Ports.StopBits]::$stopValue)
    $serial.ReadTimeout = 200
    $serial.DtrEnable = $true
    $serial.RtsEnable = $true
    $serial.Open()
    Send-Json @{ event = 'opened'; port = $Port }
    Add-Type -TypeDefinition @'
using System;
using System.Threading.Tasks;
public static class SerialStopSignal {
    public static Task<string> Read() { return Task.Run(() => Console.ReadLine()); }
}
'@
    $stopTask = [SerialStopSignal]::Read()
    $buffer = New-Object byte[] 4096
    while (-not $stopTask.IsCompleted) {
        $available = $serial.BytesToRead
        if ($available -gt 0) {
            $count = $serial.Read($buffer, 0, [Math]::Min($available, $buffer.Length))
            Send-Json @{ data = [Convert]::ToBase64String($buffer, 0, $count) }
        } else { Start-Sleep -Milliseconds 20 }
    }
} catch {
    Send-Json @{ error = $_.Exception.Message }
    exit 1
} finally {
    if ($null -ne $serial) { $serial.Close(); $serial.Dispose() }
}
