#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NET_NAME="dockethall-test-net-$$"
PG_NAME="dockethall-test-pg-$$"

cleanup() {
  docker stop "$PG_NAME" >/dev/null 2>&1 || true
  docker network rm "$NET_NAME" >/dev/null 2>&1 || true
}
trap cleanup EXIT

cd "$ROOT"
docker build -q -t dockethall-api-test:latest --target dev api >/dev/null
API_IMAGE=dockethall-api-test:latest
PG_IMAGE=postgres:16-alpine
CLOCK=()
# TEST_DAYS_AHEAD=400 runs the tests as they will run in 400 days, to find dates that stop working.
# TEST_SECONDS_AHEAD=5400 does the same for a time of day, such as the evening, when UTC is already on tomorrow.
if [ -n "${TEST_DAYS_AHEAD:-}" ] && [ -n "${TEST_SECONDS_AHEAD:-}" ]; then
  echo "Set TEST_DAYS_AHEAD or TEST_SECONDS_AHEAD, not both" >&2
  exit 2
fi
if [ -n "${TEST_DAYS_AHEAD:-}${TEST_SECONDS_AHEAD:-}" ]; then
  # Debian's libfaketime has a fault that ends each thread's wait for its turn at once, so the tests take five times as long.
  # This builds 0.9.14, named by its commit, in which that is fixed. Git is also for the tests of the scripts that use it.
  docker build -q -t dockethall-test-later-api - >/dev/null <<< "FROM $API_IMAGE
USER root
RUN apt-get update -qq && apt-get install -qq -y --no-install-recommends ca-certificates gcc git libc6-dev make \\
 && git init -q /faketime && cd /faketime \\
 && git fetch -q --depth 1 https://github.com/wolfcw/libfaketime c88b79b4e9cc1c94294037b4677b69185861c2a1 \\
 && git checkout -q FETCH_HEAD && make -s -C src libfaketimeMT.so.1 && cp src/libfaketimeMT.so.1 /libfaketime.so"
  docker build -q -t dockethall-test-later-db - >/dev/null <<< "FROM $PG_IMAGE
RUN apk add -q libfaketime && ln -s /usr/lib/faketime/libfaketimeMT.so.1 /libfaketime.so"
  API_IMAGE=dockethall-test-later-api PG_IMAGE=dockethall-test-later-db
  AHEAD="${TEST_SECONDS_AHEAD:-${TEST_DAYS_AHEAD:-}d}"
  CLOCK=(-e LD_PRELOAD=/libfaketime.so -e "FAKETIME=+$AHEAD" -e FAKETIME_DONT_FAKE_MONOTONIC=1
    -e NO_FAKE_STAT=1 -e FAKETIME_DISABLE_SHM=1)  # PostgreSQL ends when its processes share the lock for these
  echo "For the tests it is $(docker run --rm "${CLOCK[@]}" "$API_IMAGE" date)."
fi
docker rm -f "$PG_NAME" >/dev/null 2>&1 || true
docker network create "$NET_NAME" >/dev/null 2>&1 || true
docker run -d --rm --name "$PG_NAME" --network "$NET_NAME" \
  -e POSTGRES_DB=dockethall_test \
  -e POSTGRES_USER=dockethall \
  -e POSTGRES_PASSWORD=testpassword \
  ${CLOCK[@]+"${CLOCK[@]}"} \
  "$PG_IMAGE" -c max_locks_per_transaction=256 >/dev/null  # each test city takes thousands of locks to make or drop

pg_ready=0
for _ in $(seq 1 20); do
  if docker exec "$PG_NAME" pg_isready -h 127.0.0.1 -U dockethall -d dockethall_test >/dev/null 2>&1; then
    pg_ready=1
    break
  fi
  sleep 1
done
if [ "$pg_ready" -ne 1 ]; then
  echo "PostgreSQL test container failed to become ready within 20s" >&2
  exit 1
fi

# Test processes, each with its own database. PYTEST_WORKERS=0 runs everything in one process.
WORKERS="${PYTEST_WORKERS:-4}"

# "plant-bugs" as the first word runs scripts/plant_bugs.py instead; the rest are its options. See tests/README.md.
COMMAND=(pytest --tb=short -n "$WORKERS")
if [ "${1:-}" = "plant-bugs" ]; then
  shift
  COMMAND=(python scripts/plant_bugs.py --processes "$WORKERS")
fi

docker run --rm --user root --network "$NET_NAME" \
  -v "$ROOT:/workspace" -w /workspace \
  -e DOCKETHALL_TEST_PG=1 \
  -e POSTGRES_HOST="$PG_NAME" \
  -e POSTGRES_PORT=5432 \
  -e POSTGRES_DB=dockethall_test \
  -e POSTGRES_USER=dockethall \
  -e POSTGRES_PASSWORD=testpassword \
  -e TEST_SHARD \
  ${CLOCK[@]+"${CLOCK[@]}"} \
  "$API_IMAGE" \
  "${COMMAND[@]}" "$@"
