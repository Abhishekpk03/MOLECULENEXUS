param([string]$DatabaseName = 'qa.db')
$ErrorActionPreference = 'Stop'
if ($DatabaseName -notmatch '^qa[-a-zA-Z0-9_]*\.db$') { throw 'QA database names must stay inside the test workspace.' }
$workspaceRoot = Split-Path -Parent $PSScriptRoot
$qaRoot = Join-Path $workspaceRoot 'runtime/browser-tests'
$credentials = Get-Content -LiteralPath (Join-Path $qaRoot 'credentials.json') -Raw | ConvertFrom-Json
$env:NEXUS_ENVIRONMENT = 'development'
$env:NEXUS_DATABASE_URL = 'sqlite:///' + (Join-Path $qaRoot $DatabaseName).Replace('\', '/')
$env:NEXUS_STORAGE_PATH = Join-Path $qaRoot 'objects'
$env:NEXUS_BOOTSTRAP_EMAIL = $credentials.email
$env:NEXUS_BOOTSTRAP_PASSWORD = $credentials.password
$env:NEXUS_ENABLE_PUBLIC_DOWNLOADS = 'false'
$env:NEXUS_EMBEDDED_WORKER = 'true'
Set-Location -LiteralPath (Join-Path $workspaceRoot 'backend')
& '.venv/Scripts/python.exe' -m uvicorn app.main:app --host 127.0.0.1 --port 8000
