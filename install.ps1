param([switch]$ConfigureCodex, [switch]$Direct)
$ErrorActionPreference = 'Stop'
$toolRoot = $PSScriptRoot
$toolPython = Join-Path $toolRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $toolPython)) {
    py -3.13 -m venv (Join-Path $toolRoot '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.13 venv creation failed' }
}
$lockFile = Join-Path $toolRoot 'requirements.lock.txt'
if (Test-Path -LiteralPath $lockFile) {
    & $toolPython -m pip install -r $lockFile
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
}
& $toolPython -m pip install -e $toolRoot
if ($LASTEXITCODE -ne 0) { throw 'Package installation failed' }
if ($Direct) {
    & $toolPython -m pip install -e "${toolRoot}[direct]"
    if ($LASTEXITCODE -ne 0) { throw 'Direct backend installation failed' }
}
& $toolPython -m superebpro.cli doctor
if ($LASTEXITCODE -ne 0) { throw 'Environment check failed' }
if ($ConfigureCodex) {
    & $toolPython (Join-Path $toolRoot 'scripts\configure_codex.py')
    if ($LASTEXITCODE -ne 0) { throw 'Codex registration failed' }
}
