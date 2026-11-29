param([string]$View='Геометрический фактор')
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
. (Join-Path $PSScriptRoot 'show_compact_desktop.ps1') -View $View
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$p=Get-Process CalibrationRNS | Where-Object {$_.MainWindowHandle -ne 0} | Select-Object -First 1
$root=[System.Windows.Automation.AutomationElement]::FromHandle($p.MainWindowHandle)
foreach($name in @('Пример','Рассчитать')){
 $condition=New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty,$name)
 $button=$null
 for($i=0;$i -lt 150;$i++){$matches=$root.FindAll([System.Windows.Automation.TreeScope]::Descendants,$condition);foreach($candidate in $matches){if($candidate.Current.IsEnabled -and -not $candidate.Current.IsOffscreen){$button=$candidate;break}};if($button){break};Start-Sleep -Milliseconds 100}
 if(-not $button){throw 'Не найдена кнопка калькулятора'}
 Invoke-Element $button
}
Write-Output 'Calculator example displayed; values not printed.'
