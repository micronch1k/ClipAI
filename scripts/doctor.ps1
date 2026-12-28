. "$PSScriptRoot\common.ps1"
& $Python -m backend.core
Assert-ClipExit
