# One-command start on Windows:  right-click > Run with PowerShell,  or:  powershell -ExecutionPolicy Bypass -File start.ps1
# First run installs everything; later runs just start the two servers.
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot

Write-Host "== Backend ==" -ForegroundColor Cyan
Set-Location "$root\backend"
if (-not (Test-Path .venv)) {
    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -q -r requirements.txt -r requirements-embeddings.txt
}
if (-not (Test-Path .env)) { .\.venv\Scripts\python.exe -m app.setup }
Start-Process -FilePath ".\.venv\Scripts\python.exe" -ArgumentList "-m uvicorn app.main:app --port 8000" -WorkingDirectory "$root\backend"

Write-Host "== Frontend ==" -ForegroundColor Cyan
Set-Location "$root\frontend"
if (-not (Test-Path node_modules)) { npm install --no-audit --no-fund }
if (-not (Test-Path .next\BUILD_ID)) { npm run build }
Start-Process -FilePath "npm.cmd" -ArgumentList "run start -- -p 3000" -WorkingDirectory "$root\frontend"

$pw = (Select-String -Path "$root\backend\.env" -Pattern '^SEED_PASSWORD=(.*)$').Matches[0].Groups[1].Value
Write-Host ""
Write-Host "Open http://localhost:3000   (login: editor / admin / viewer / reviewer, password: $pw)" -ForegroundColor Green
Start-Sleep 6
Start-Process "http://localhost:3000"
