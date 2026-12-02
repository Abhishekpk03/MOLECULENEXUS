$ErrorActionPreference = 'Stop'
$workspaceRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath (Join-Path $workspaceRoot 'frontend')
& node scripts/prepare-science.mjs
& npm.cmd run dev
