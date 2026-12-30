#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "=== Tier 1: Backend tests that need no database ==="
cd "$ROOT"
pytest -m "not db"

echo "=== Tier 1b: Frontend Vitest + Vite build ==="
cd "$ROOT/web"
npm test
npm run build

if [[ -n "${DOCKETHALL_LIVE_URL:-}" ]]; then
  echo "=== Tier 3: Live smoke + Playwright E2E ($DOCKETHALL_LIVE_URL) ==="
  cd "$ROOT"
  pytest tests/journeys/test_live_smoke.py -v
  cd "$ROOT/e2e"
  npx playwright test
fi
