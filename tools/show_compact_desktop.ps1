param([string]$View='Геометрический фактор')
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
function Invoke-Element($element){
 $pattern=$null
 if($element.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern,[ref]$pattern)){$pattern.Invoke();return}
 if($element.TryGetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern,[ref]$pattern)){$pattern.Select();return}
 if($element.TryGetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern,[ref]$pattern)){if($pattern.Current.ToggleState -ne [System.Windows.Automation.ToggleState]::On){$pattern.Toggle()};return}
 throw 'Элемент ещё не готов к нажатию'
}

$p=Get-Process CalibrationRNS | Where-Object {$_.MainWindowHandle -ne 0} | Select-Object -First 1
$root=[System.Windows.Automation.AutomationElement]::FromHandle($p.MainWindowHandle)
$buttons=$root.FindAll([System.Windows.Automation.TreeScope]::Descendants,(New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Button)))
foreach($button in $buttons){
 if($button.Current.Name.Contains('текущая')){Invoke-Element $button;
  for($i=0;$i -lt 100;$i++){Start-Sleep -Milliseconds 100;$waiting=$root.FindAll([System.Windows.Automation.TreeScope]::Descendants,(New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Button)));$visible=$false;foreach($candidate in $waiting){if($candidate.Current.Name.Contains('текущая') -and -not $candidate.Current.IsOffscreen){$visible=$true;break}};if(-not $visible){break}};break}
}
$buttons=$root.FindAll([System.Windows.Automation.TreeScope]::Descendants,(New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Button)))
foreach($button in $buttons){if($button.Current.Name -eq $View ){Invoke-Element $button;break}}
Write-Output 'Native requested view selected.'
