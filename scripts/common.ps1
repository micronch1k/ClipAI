$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$Python = Join-Path $PWD '.venv\Scripts\python.exe'
function Assert-ClipExit {
    if ($LASTEXITCODE -ne 0) { throw "Command exited with $LASTEXITCODE" }
}
function Get-ClipRuntime {
    $command = Get-Command node.exe -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    $runtime = Get-ChildItem -Path "$env:ProgramFiles\WindowsApps\OpenAI.CodexPrimaryRuntime.*\dependencies\node\bin\node.exe" -ErrorAction SilentlyContinue | Select-Object -Last 1
    if ($runtime) { return $runtime.FullName }
    throw 'Node 22.12+ or 24 LTS required for setup/build.'
}
