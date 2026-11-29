param([string]$ExpressionFile='', [string]$Expression='JSON.stringify({title:document.title,calculatorTab:!!document.querySelector("[data-view=calculator]"),ready:!document.querySelector("[data-view=calculator]")?.disabled})')
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
if($ExpressionFile){$Expression=Get-Content -LiteralPath $ExpressionFile -Raw -Encoding UTF8}
$pages=Invoke-RestMethod 'http://127.0.0.1:9227/json/list'
$page=$pages | Where-Object {$_.type -eq 'page'} | Select-Object -First 1
$ws=New-Object System.Net.WebSockets.ClientWebSocket
$ct=[Threading.CancellationToken]::None
$null=$ws.ConnectAsync([uri]$page.webSocketDebuggerUrl,$ct).GetAwaiter().GetResult()
$request=@{id=1;method='Runtime.evaluate';params=@{expression=$Expression;returnByValue=$true;awaitPromise=$true}} | ConvertTo-Json -Depth 8 -Compress
$bytes=[Text.Encoding]::UTF8.GetBytes($request)
$null=$ws.SendAsync([ArraySegment[byte]]::new($bytes),[Net.WebSockets.WebSocketMessageType]::Text,$true,$ct).GetAwaiter().GetResult()
$buffer=New-Object byte[] 65536
while($true){
 $text=''
 do{$result=$ws.ReceiveAsync([ArraySegment[byte]]::new($buffer),$ct).GetAwaiter().GetResult();$text += [Text.Encoding]::UTF8.GetString($buffer,0,$result.Count)}while(-not $result.EndOfMessage)
 $response=$text | ConvertFrom-Json
 if($response.id -eq 1){$response.result | ConvertTo-Json -Depth 12 -Compress;break}
}
$ws.Dispose()
Get-Process CalibrationRNS -ErrorAction SilentlyContinue | Where-Object {$_.MainWindowHandle -ne 0} | Select-Object Id,MainWindowTitle,Responding | ConvertTo-Json -Compress
