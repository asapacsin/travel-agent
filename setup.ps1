param([string]$Python = '')
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not $Python) {
    $bundled = Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
    if (Test-Path -LiteralPath $bundled) { $Python = $bundled } else { $Python = 'python' }
}
$scratch = Join-Path $PSScriptRoot '.setup-tmp'
New-Item -ItemType Directory -Force -Path $scratch | Out-Null
$env:TEMP = $scratch
$env:TMP = $scratch
& $Python -m venv .venv
if ($LASTEXITCODE) { throw 'Python 3.12 or 3.13 is required.' }
$venvPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
& $venvPython -m pip install --no-cache-dir -r requirements.txt
if ($LASTEXITCODE) { throw 'Dependency installation failed.' }
# Use the immutable official source archive; avoid Git ownership and wheel-builder
# failures under restricted Windows accounts. Document extraction extras are unnecessary.
& $venvPython bootstrap_runtime.py
if ($LASTEXITCODE) { throw 'Graphon installation failed.' }
& $venvPython build.py
if ($LASTEXITCODE) { throw 'Package build failed.' }
& $venvPython test_workflow.py
if ($LASTEXITCODE) { throw 'Workflow regression tests failed.' }
Write-Host 'Setup, build, and workflow tests passed.'
