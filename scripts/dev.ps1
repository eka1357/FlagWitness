# Start FlagWitness locally on Windows PowerShell (FastAPI loopback + Next.js dev/prod)
param(
    [switch]$EnableDemoWrites
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot

if ($EnableDemoWrites) {
    $env:FLAGWITNESS_ENABLE_DEMO_WRITES = "true"
    Write-Host "[FlagWitness] Demo target writes ENABLED (explicit human approval still required per operation)." -ForegroundColor Yellow
} else {
    Write-Host "[FlagWitness] Demo target writes use .env default (pass -EnableDemoWrites to allow approval-gated fw-target writes)." -ForegroundColor Cyan
}

Write-Host "[FlagWitness] Starting FastAPI on http://127.0.0.1:8000 ..." -ForegroundColor Green
$apiProc = Start-Process -FilePath "uv" -ArgumentList @("run", "uvicorn", "flagwitness.main:get_app", "--factory", "--host", "127.0.0.1", "--port", "8000") -WorkingDirectory (Join-Path $RepoRoot "apps\api") -PassThru

Write-Host "[FlagWitness] Starting Next.js on http://127.0.0.1:3000 ..." -ForegroundColor Green
$webProc = Start-Process -FilePath "npm.cmd" -ArgumentList @("run", "dev") -WorkingDirectory (Join-Path $RepoRoot "apps\web") -PassThru

Write-Host "[FlagWitness] Open http://127.0.0.1:3000 in your browser. Press Ctrl+C to stop both processes." -ForegroundColor White
try {
    Wait-Process -Id $apiProc.Id, $webProc.Id
} finally {
    if (-not $apiProc.HasExited) { Stop-Process -Id $apiProc.Id -Force }
    if (-not $webProc.HasExited) { Stop-Process -Id $webProc.Id -Force }
}
