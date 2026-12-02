$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$sitePython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $sitePython)) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.11+ is required.' }
}
& $sitePython -c "import fastapi, uvicorn, httpx"
if ($LASTEXITCODE -ne 0) {
    & $sitePython -m pip install -r (Join-Path $PSScriptRoot '软件工程\backend\requirements.txt') -i https://pypi.tuna.tsinghua.edu.cn/simple
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
}
$sitePort = if ($args.Count -gt 0) { [int]$args[0] } else { 8000 }
$env:PROBE_AUTOSTART = '1'
$env:PROBE_SOURCE = 'campus_wall'
$env:ADMIN_REGISTRATION_CODE = '123'
# Local course-demo administrator registration invite code.
Set-Location -LiteralPath (Join-Path $PSScriptRoot '软件工程\backend')
Write-Host "Open http://127.0.0.1:$sitePort/"
& $sitePython -m uvicorn main:app --host 127.0.0.1 --port $sitePort
