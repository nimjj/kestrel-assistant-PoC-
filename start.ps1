# One command starts everything:  .\start.ps1
# Database (Docker) + backend (FastAPI) + frontend (Vite), then opens the browser.
param([switch]$NoBrowser)
$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
Set-Location $Root
$Logs = Join-Path $Root ".logs"; New-Item -ItemType Directory -Force $Logs | Out-Null
$Py = Join-Path $Root "backend\.venv\Scripts\python.exe"

function Step($m) { Write-Host "==> $m" -ForegroundColor Cyan }
function Warn($m) { Write-Host "!!  $m" -ForegroundColor Yellow }

# 1. .env (generated once, with random passwords; never committed)
if (-not (Test-Path .env)) {
  Step "Creating .env with generated passwords"
  function New-Secret { -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 24 | ForEach-Object { [char]$_ }) }
  $c = (Get-Content .env.example -Raw) `
    -replace 'POSTGRES_PASSWORD=change-me\r?\n', ("POSTGRES_PASSWORD=" + (New-Secret) + "`n") `
    -replace 'KESTREL_RO_PASSWORD=change-me-too', ("KESTREL_RO_PASSWORD=" + (New-Secret))
  [IO.File]::WriteAllText("$Root\.env", $c)
}
$cfg = @{}
Get-Content .env | ForEach-Object { if ($_ -match '^\s*([A-Z_]+)=(.*)$') { $cfg[$Matches[1]] = $Matches[2].Trim() } }
$BackendPort = if ($cfg.BACKEND_PORT) { $cfg.BACKEND_PORT } else { "8010" }
$FrontendPort = if ($cfg.FRONTEND_PORT) { $cfg.FRONTEND_PORT } else { "5173" }
$OllamaUrl = if ($cfg.OLLAMA_URL) { $cfg.OLLAMA_URL } else { "http://127.0.0.1:11434" }

# 2. Stop a previous run of this project (only the processes this script started)
& "$Root\stop.ps1" -Quiet

# 3. Docker + database
Step "Checking Docker"
docker info *> $null
if ($LASTEXITCODE -ne 0) {
  $dd = "$env:LOCALAPPDATA\Programs\DockerDesktop\Docker Desktop.exe"
  if (-not (Test-Path $dd)) { $dd = "C:\Program Files\Docker\Docker\Docker Desktop.exe" }
  if (-not (Test-Path $dd)) { throw "Docker is not running and Docker Desktop was not found. Install/start Docker, then re-run." }
  Warn "Starting Docker Desktop..."
  Start-Process $dd
  for ($i = 0; $i -lt 60; $i++) { Start-Sleep 3; docker info *> $null; if ($LASTEXITCODE -eq 0) { break } }
  if ($LASTEXITCODE -ne 0) { throw "Docker did not start within 3 minutes." }
}
Step "Starting database"
docker compose up -d --wait db
if ($LASTEXITCODE -ne 0) { throw "Database container failed to start (is port $($cfg.DB_PORT) in use?)." }

# 4. Python env
if (-not (Test-Path $Py)) {
  Step "Creating Python environment (first run, a few minutes)"
  python -m venv backend\.venv
  & $Py -m pip install -q --upgrade pip
  & $Py -m pip install -q -r backend\requirements.txt
}

# 5. Schema + seed (safe to repeat)
Step "Seeding database"
Push-Location backend; & $Py -m app.seed; if ($LASTEXITCODE -ne 0) { Pop-Location; throw "Seed failed" }; Pop-Location

# 6. Ollama + documents
$ollamaUp = $false; $models = @()
try { $models = (Invoke-RestMethod "$OllamaUrl/api/tags" -TimeoutSec 3).models.name; $ollamaUp = $true } catch {}
if (-not $ollamaUp) {
  Warn "Ollama is not running at $OllamaUrl. The app will start, but chat needs it. Install/start Ollama, then run: ollama pull $($cfg.LLM_MODEL); ollama pull $($cfg.EMBED_MODEL)"
} else {
  foreach ($m in @($cfg.LLM_MODEL, $cfg.EMBED_MODEL)) {
    if (-not ($models | Where-Object { $_ -eq $m -or $_ -eq "${m}:latest" })) { Warn "Model '$m' is not pulled. Run: ollama pull $m" }
  }
  if ($models | Where-Object { $_ -like "$($cfg.EMBED_MODEL)*" }) {
    Step "Indexing policy documents"
    Push-Location backend; & $Py -m app.ingest; Pop-Location
  }
}

# 7. Frontend deps
if (-not (Test-Path frontend\node_modules)) { Step "Installing frontend packages (first run)"; Push-Location frontend; npm install --no-audit --no-fund; Pop-Location }

# 8. Run backend + frontend in the background, logs in .logs\
Step "Starting backend on :$BackendPort and frontend on :$FrontendPort"
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"; $env:BACKEND_PORT = $BackendPort; $env:FRONTEND_PORT = $FrontendPort
$be = Start-Process -FilePath $Py -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", $BackendPort `
  -WorkingDirectory "$Root\backend" -RedirectStandardOutput "$Logs\backend.out.log" -RedirectStandardError "$Logs\backend.err.log" -WindowStyle Hidden -PassThru
$fe = Start-Process -FilePath "cmd.exe" -ArgumentList "/c", "npm run dev" `
  -WorkingDirectory "$Root\frontend" -RedirectStandardOutput "$Logs\frontend.out.log" -RedirectStandardError "$Logs\frontend.err.log" -WindowStyle Hidden -PassThru
"$($be.Id),$($fe.Id)" | Set-Content "$Logs\dev-pids.txt"

$ready = $false
for ($i = 0; $i -lt 40; $i++) {
  Start-Sleep 1
  # /health can take a few seconds when Ollama is down (Windows is slow to refuse the connection)
  try { Invoke-RestMethod "http://127.0.0.1:$FrontendPort/api/health" -TimeoutSec 15 | Out-Null; $ready = $true; break } catch {}
}
if (-not $ready) { Warn "Not answering yet. Check .logs\backend.err.log and .logs\frontend.err.log"; exit 1 }

Step "Ready: http://localhost:$FrontendPort   (stop with .\stop.ps1)"
if (-not $NoBrowser) { Start-Process "http://localhost:$FrontendPort" }
