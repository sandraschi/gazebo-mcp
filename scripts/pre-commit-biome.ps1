#Requires -Version 5.1
<# Fleet Biome pre-commit hook for gazebo-mcp (web_sota/). Resolves bun/node absolutely; fails loud. #>
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$web = Join-Path $root "web_sota"
if (-not (Test-Path -LiteralPath $web)) { exit 0 }
$biomeCfg = Join-Path $web "biome.json"
if (-not (Test-Path -LiteralPath $biomeCfg)) { Write-Host "biome.json missing in web_sota (skipping biome hook)."; exit 0 }
$bun = Join-Path $env:USERPROFILE ".bun\bin\bun.exe"
if (Test-Path -LiteralPath $bun) {
  Push-Location $web
  try { & $bun run biome:ci } finally { Pop-Location }
  exit $LASTEXITCODE
}
$npx = Get-Command npx.cmd -ErrorAction SilentlyContinue
if ($npx) {
  Push-Location $web
  try { & $npx.Source biome check . } finally { Pop-Location }
  exit $LASTEXITCODE
}
Write-Host "ERROR: neither bun nor npx found; cannot run Biome." -ForegroundColor Red
exit 1
