# One-command bootstrap for Phase 2: start Postgres, build app, and ingest real data from Source 1
$ErrorActionPreference = "Stop"

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example"
}

docker compose up -d --build postgres
docker compose run --rm --build app python -m src.cli ingest --source smartrecruiters
docker compose run --rm app python -m src.cli status
