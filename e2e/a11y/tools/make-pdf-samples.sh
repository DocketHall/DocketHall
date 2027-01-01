#!/usr/bin/env bash
# usage: e2e/a11y/tools/make-pdf-samples.sh <outdir>
# Writes every kind of PDF that DocketHall makes, from made-up data, and checks each with veraPDF.
# <outdir> is emptied first. Needs Docker and the image that ./scripts/test-docker.sh builds.
set -euo pipefail
[ $# -eq 1 ] || { echo "usage: $0 <outdir>" >&2; exit 2; }
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
mkdir -p "$1"
OUT=$(cd "$1" && pwd)
rm -f "$OUT"/*.pdf
chmod 777 "$OUT"
docker image inspect dockethall-api-test:latest >/dev/null 2>&1 || {
  echo "Build the test image first: ./scripts/test-docker.sh tests/rules/test_pdf_accessibility_report.py" >&2; exit 1; }
NET=pdfa-net-$$; PG=pdfa-pg-$$
trap 'docker stop $PG >/dev/null 2>&1; docker network rm $NET >/dev/null 2>&1' EXIT
docker network create $NET >/dev/null
docker run -d --rm --name $PG --network $NET -e POSTGRES_DB=t -e POSTGRES_USER=t -e POSTGRES_PASSWORD=t \
  postgres:16-alpine -c max_locks_per_transaction=256 >/dev/null
for _ in $(seq 30); do docker exec $PG pg_isready -h 127.0.0.1 -U t -d t >/dev/null 2>&1 && break; sleep 1; done
docker run --rm --user root --network $NET -v "$ROOT:/workspace" -v "$OUT:/samples" -w /workspace \
  -e DOCKETHALL_TEST_PG=1 -e POSTGRES_HOST=$PG -e POSTGRES_PORT=5432 -e POSTGRES_DB=t -e POSTGRES_USER=t -e POSTGRES_PASSWORD=t \
  -e PDF_SAMPLES_DIR=/samples -e PYTHONDONTWRITEBYTECODE=1 dockethall-api-test:latest \
  pytest -q -p no:cacheprovider tests/features/documents/test_every_kind_of_generated_pdf.py 2>&1 | tail -3
# The same veraPDF that CI uses
IMG="verapdf/cli:v1.30.4@sha256:63368707c56282f201d51c04b6697e0f25ba80fae48a855955cecb31512f2d88"
docker run --rm -v "$OUT:/data:ro" --entrypoint sh $IMG \
  -c 'for f in /data/*.pdf; do /opt/verapdf/verapdf --flavour ua1 --format text "$f"; done' 2>&1 | sed 's#/data/##'
