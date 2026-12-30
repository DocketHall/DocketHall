#!/usr/bin/env bash
set -euo pipefail

# Restore the demo database and local files from the golden snapshot (~3-5 seconds).
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SNAP_DIR="${SNAP_DIR:-/var/lib/dockethall-demo}"

exec 9>"/tmp/dockethall-demo-reset.lock"
if command -v flock >/dev/null 2>&1 && ! flock -n 9; then
  echo "ERROR: Another demo-reset is already in progress." >&2
  exit 1
fi

if [[ ! -f "$SNAP_DIR/demo_seed.sql" ]] || [[ ! -f "$SNAP_DIR/demo_files.tar.gz" ]]; then
  echo "ERROR: Snapshot files missing in $SNAP_DIR" >&2
  exit 1
fi

cd "$ROOT"

CODE_UPDATED=0

# Move the checkout to the newest verified code. Unverified code is never used;
# any problem here only means the reset continues on the code already installed.
update_checkout() {
  local target="refs/remotes/origin/main"
  # shellcheck source=scripts/release-tag.sh
  . "$ROOT/scripts/release-tag.sh"
  if ! fetch_branch_and_release_tags main; then
    echo "WARNING: git fetch failed; continuing with existing code" >&2
    return 0
  fi
  if [ "${DOCKETHALL_VERIFY_GIT_SIG:-true}" = "true" ]; then
    if ! use_installed_release_key; then
      echo "WARNING: the release signing key could not be loaded from the installed version; continuing with existing code" >&2
      return 0
    fi
    if ! target="$(verified_release_ref main HEAD)"; then
      echo "WARNING: origin/main is not signed with the release key and no newer signed release exists; continuing with existing code" >&2
      return 0
    fi
  fi
  if [ "$(git rev-parse HEAD)" = "$(git rev-parse "${target}^{commit}")" ]; then
    return 0
  fi
  echo "==> Updating to ${target}"
  if git merge --ff-only "$target"; then
    CODE_UPDATED=1
  else
    echo "WARNING: git merge --ff-only failed; continuing with existing code" >&2
  fi
}

if [ -d .git ]; then
  echo "==> Checking for a newer verified version..."
  update_checkout
fi

# shellcheck disable=SC2329  # run by the trap below
ensure_api_started() {
  docker compose -f docker-compose.demo.yml start api >/dev/null 2>&1 || true
}
trap ensure_api_started EXIT

echo "==> Stopping API container for clean restore..."
docker compose -f docker-compose.demo.yml stop api

echo "==> Restoring Postgres snapshot..."
docker compose -f docker-compose.demo.yml exec -T db \
  psql -U dockethall -d dockethall -v ON_ERROR_STOP=1 -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;" >/dev/null
docker compose -f docker-compose.demo.yml exec -T db \
  psql -U dockethall -d dockethall -v ON_ERROR_STOP=1 < "$SNAP_DIR/demo_seed.sql" >/dev/null

echo "==> Restoring local uploads snapshot..."
docker compose -f docker-compose.demo.yml run -T --rm --no-deps --entrypoint sh api -c \
  'find /data/records -mindepth 1 -delete && tar -xzf - -C /data/records' < "$SNAP_DIR/demo_files.tar.gz"

if [[ "$CODE_UPDATED" -eq 1 ]]; then
  echo "==> Rebuilding and restarting demo containers for new commit..."
  docker compose -f docker-compose.demo.yml up -d --build api web
else
  echo "==> Starting API container..."
  docker compose -f docker-compose.demo.yml start api
fi

for _ in $(seq 1 90); do
  if curl -fsS http://127.0.0.1:8080/api/health >/dev/null 2>&1; then
    echo "Demo reset complete!"
    exit 0
  fi
  sleep 1
done

echo "WARNING: /api/health did not respond within 90s" >&2
echo "         If the api log says that the database is too old, or that an earlier version made it, the snapshot is too old for this code:" >&2
echo "         set the demo up again with an empty database, then run scripts/demo-snapshot.sh." >&2
exit 1
