# Stops the backend and frontend that start.ps1 launched (by saved PID). Leaves the database container
# running; pass -Db to stop it too. Never touches other projects' containers or processes.
param([switch]$Quiet, [switch]$Db)
$pidFile = Join-Path $PSScriptRoot ".logs\dev-pids.txt"
if (Test-Path $pidFile) {
  foreach ($id in ((Get-Content $pidFile) -split ",")) {
    if ($id -match '^\d+$') { taskkill /T /F /PID $id *> $null }
  }
  Remove-Item $pidFile -Force
  if (-not $Quiet) { Write-Host "Stopped backend and frontend." }
} elseif (-not $Quiet) { Write-Host "Nothing to stop." }
if ($Db) { Set-Location $PSScriptRoot; docker compose stop db }
