# Windows mirror of ./check.
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONUTF8 = "1"

uv run ruff check .
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

uv run ruff format --check .
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

uv run mypy
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

uv run pytest
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

uv run python -m room_scout.contract_gen --check
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

pnpm --dir web typecheck
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

pnpm --dir web test
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

pnpm --dir web build
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

exit 0
