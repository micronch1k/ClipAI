param([switch]$Browser)
. "$PSScriptRoot\common.ps1"
& "$PSScriptRoot\build.ps1"
& $Python -m pytest -q
Assert-ClipExit
if ($Browser) {
    & $Python -m scripts.browser
    Assert-ClipExit
}
