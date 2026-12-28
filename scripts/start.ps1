param([switch]$OpenBrowser)
. "$PSScriptRoot\common.ps1"
if (!(Test-Path $Python) -or !(Test-Path frontend\dist\index.html)) { throw 'Run scripts\setup.ps1 first.' }
if ($OpenBrowser) { & $Python -m backend.main --open-browser }
else { & $Python -m backend.main }
Assert-ClipExit
