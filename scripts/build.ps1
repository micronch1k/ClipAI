. "$PSScriptRoot\common.ps1"
$node = Get-ClipRuntime
Push-Location frontend
try {
    & $node node_modules\typescript\bin\tsc
    Assert-ClipExit
    & $node node_modules\vite\bin\vite.js build
    Assert-ClipExit
} finally { Pop-Location }
