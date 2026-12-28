param([string]$PythonPath, [switch]$IncludeYuNet)
. "$PSScriptRoot\common.ps1"
$ProgressPreference = 'SilentlyContinue'
New-Item -ItemType Directory -Force .tools | Out-Null
$node = Get-ClipRuntime
if (!(Test-Path $Python)) {
    if ($PythonPath) { & $PythonPath -m venv .venv }
    elseif (Get-Command py.exe -ErrorAction SilentlyContinue) { py.exe -3.12 -m venv .venv }
    else {
        $BundledPython = Join-Path (Split-Path $node) '..\..\python\python.exe'
        if (Test-Path $BundledPython) { & $BundledPython -m venv .venv }
        else { python.exe -m venv .venv }
    }
    Assert-ClipExit
}
& $Python -c "import sys; assert sys.version_info[:2]==(3,12), 'Use Python 3.12 x64'"
Assert-ClipExit
& $Python -m pip install --disable-pip-version-check --cache-dir .tools\pip -r requirements.lock.txt
Assert-ClipExit
& $Python -m pip check
Assert-ClipExit

function Get-ClipArchive($Url,$File,$Hash) {
    if (!(Test-Path $File) -or (Get-FileHash $File).Hash -ne $Hash) {
        curl.exe -fLsS --retry 2 --max-time 1200 $Url -o "$File.part"
        Assert-ClipExit
        if ((Get-FileHash "$File.part").Hash -ne $Hash) { throw "Unexpected checksum for $File. Verify the distribution." }
        Move-Item -LiteralPath "$File.part" -Destination $File -Force
    }
}
Get-ClipArchive 'https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-9.1-essentials_build.zip' '.tools\ffmpeg91.zip' 'B9BBBB3ACECE000CBEEC994F856649354E52C773807841E78908374B24D658FD'
tar.exe -xf .tools\ffmpeg91.zip -C .tools --strip-components 2 '*/bin/*.exe'
Assert-ClipExit
if ($IncludeYuNet) {
    Get-ClipArchive 'https://huggingface.co/opencv/face_detection_yunet/resolve/main/face_detection_yunet_2023mar.onnx' 'backend\yunet\yunet.onnx' '8F2383E4DD3CFBB4553EA8718107FC0423210DC964F9F4280604804ED2552FA4'
}
Get-ClipArchive 'https://registry.npmjs.org/npm/-/npm-11.6.2.tgz' '.tools\npm.tgz' '585F95094EE5CB2788EE11D90F2A518A7C9EF6E083FA141D0B63CA3383675A20'
tar.exe -xf .tools\npm.tgz -C .tools
Assert-ClipExit
& $node .tools\package\bin\npm-cli.js ci --prefix frontend --cache .tools\npm-cache --no-audit --no-fund
Assert-ClipExit
& "$PSScriptRoot\build.ps1"
& "$PSScriptRoot\doctor.ps1"
