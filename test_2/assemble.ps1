$ErrorActionPreference = 'Stop'
$parts = @(Get-ChildItem -LiteralPath $PSScriptRoot -Filter 'scenario.zip.part.*' -File | Sort-Object Name)
if ($parts.Count -eq 0) { throw 'Части архива не найдены.' }
$target = Join-Path $PSScriptRoot 'scenario.zip'
$output = [IO.File]::Create($target)
try {
    foreach ($part in $parts) {
        $inputFile = [IO.File]::OpenRead($part.FullName)
        try { $inputFile.CopyTo($output) }
        finally { $inputFile.Dispose() }
    }
}
finally { $output.Dispose() }
$expected = (Get-Content -LiteralPath (Join-Path $PSScriptRoot 'sha256.txt') -Raw).Trim().Split(' ')[0].ToLowerInvariant()
$actual = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actual -ne $expected) { throw 'Контрольная сумма архива не совпала. Повторите git pull и сборку.' }
Write-Output "Архив готов: $target"
