$ErrorActionPreference = 'Stop'
$workspaceRoot = Split-Path -Parent $PSScriptRoot
$runtimeRoot = Join-Path $workspaceRoot 'runtime'
New-Item -ItemType Directory -Path $runtimeRoot -Force | Out-Null
$backendRoot = Join-Path $workspaceRoot 'backend'
$pythonPath = Join-Path $backendRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {
    & py -3 -m venv (Join-Path $backendRoot '.venv')
    & $pythonPath -m pip install -r (Join-Path $backendRoot 'requirements-dev.txt')
}
if (-not (Test-Path -LiteralPath (Join-Path $workspaceRoot 'frontend/node_modules/next'))) {
    & npm.cmd install --prefix (Join-Path $workspaceRoot 'frontend') --include=optional
}
$api = Start-Process -FilePath $pythonPath -ArgumentList @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8000') -WorkingDirectory $backendRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $runtimeRoot 'api.log') -RedirectStandardError (Join-Path $runtimeRoot 'api-errors.log')
$frontend = Start-Process -FilePath 'powershell.exe' -ArgumentList @('-NoProfile', '-File', ('"' + (Join-Path $PSScriptRoot 'frontend-dev.ps1') + '"')) -WorkingDirectory (Join-Path $workspaceRoot 'frontend') -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $runtimeRoot 'frontend.log') -RedirectStandardError (Join-Path $runtimeRoot 'frontend-errors.log')
@{ api = $api.Id; frontend = $frontend.Id; started_at = (Get-Date).ToString('o') } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $runtimeRoot 'dev-processes.json')
Write-Output 'MolecuLens Nexus is starting at http://127.0.0.1:3000.'
Write-Output 'Initial development credentials are in backend/runtime/bootstrap.json.'
