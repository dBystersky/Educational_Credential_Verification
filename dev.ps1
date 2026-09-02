<#
.SYNOPSIS
  Windows task runner. Same targets as the Makefile, for shells without `make`.
.EXAMPLE
  .\dev.ps1 up
  .\dev.ps1 test
#>
param(
    [Parameter(Position = 0)]
    [ValidateSet('up', 'down', 'logs', 'api-logs', 'shell', 'mongo', 'test', 'lint', 'rebuild', 'tools', 'clean', 'help')]
    [string]$Task = 'help'
)

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

function Get-EnvValue($name, $fallback) {
    if (-not (Test-Path .env)) { return $fallback }
    $line = Select-String -Path .env -Pattern "^$name=(.*)$" | Select-Object -First 1
    if ($null -eq $line) { return $fallback }
    return $line.Matches[0].Groups[1].Value
}

switch ($Task) {
    'up' {
        if (-not (Test-Path .env)) { Copy-Item .env.example .env; Write-Host 'created .env' }
        docker compose up -d --build
        Write-Host ''
        Write-Host '  API   http://localhost:8000/docs'
        Write-Host '  Web   http://localhost:5173'
    }
    'down'     { docker compose down }
    'logs'     { docker compose logs -f }
    'api-logs' { docker compose logs -f api }
    'shell'    { docker compose exec api bash }
    'mongo' {
        $user = Get-EnvValue 'MONGO_ROOT_USER' 'ecv'
        $pass = Get-EnvValue 'MONGO_ROOT_PASSWORD' 'devpassword'
        $db   = Get-EnvValue 'MONGO_DB' 'credential_verification'
        docker compose exec mongo mongosh -u $user -p $pass --authenticationDatabase admin $db
    }
    'test'    { docker compose exec api pytest -q }
    'lint'    { docker compose exec api ruff check app tests }
    'rebuild' { docker compose build --no-cache; docker compose up -d }
    'tools'   { docker compose --profile tools up -d; Write-Host '  Mongo GUI  http://localhost:8081' }
    'clean'   { docker compose down -v }
    'help' {
        Write-Host 'Usage: .\dev.ps1 <task>'
        Write-Host ''
        Write-Host '  up        Build and start the stack'
        Write-Host '  down      Stop the stack (data preserved)'
        Write-Host '  logs      Tail all service logs'
        Write-Host '  api-logs  Tail API logs only'
        Write-Host '  shell     Shell into the API container'
        Write-Host '  mongo     mongosh session against the app database'
        Write-Host '  test      Run the API test suite'
        Write-Host '  lint      Ruff check the API'
        Write-Host '  rebuild   Rebuild images from scratch'
        Write-Host '  tools     Start the stack plus mongo-express (localhost:8081)'
        Write-Host '  clean     Stop and DELETE all volumes (database + uploads)'
    }
}
