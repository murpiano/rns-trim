$ErrorActionPreference='Stop'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$p=Get-Process CalibrationRNS | Where-Object {$_.MainWindowHandle -ne 0} | Select-Object -First 1
$root=[System.Windows.Automation.AutomationElement]::FromHandle($p.MainWindowHandle)
$all=$root.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.Condition]::TrueCondition)
$data=@{lat=@{};lon=@{}}
foreach($e in $all){
 $name=$e.Current.Name
 if(-not $name.StartsWith('Точка измерений: ')){continue}
 $axis=if($name.Contains('широта')){'lat'}elseif($name.Contains('долгота')){'lon'}else{continue}
 $part=if($name.Contains('градусы')){'degrees'}elseif($name.Contains('минуты')){'minutes'}elseif($name.Contains('секунды')){'seconds'}elseif($name.Contains('полушарие')){'hemisphere'}else{continue}
 $pattern=$null
 if($e.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern,[ref]$pattern)){$data[$axis][$part]=$pattern.Current.Value}
 elseif($e.TryGetCurrentPattern([System.Windows.Automation.SelectionPattern]::Pattern,[ref]$pattern)){$selected=$pattern.GetCurrentSelection();if($selected.Count){$data[$axis][$part]=$selected[0].Current.Name}}
}
if(-not $data.lat.ContainsKey('degrees') -or -not $data.lon.ContainsKey('degrees')){throw 'Coordinate inputs were not found'}
$target=Join-Path (Split-Path $PSScriptRoot) 'data\calculator-example-input.json'
[IO.File]::WriteAllText($target,($data | ConvertTo-Json -Depth 4),[Text.UTF8Encoding]::new($false))
Write-Output 'Current calculator fields captured locally; values not printed.'
