#!/usr/bin/env bash
# Measure the app under load.
#
#   scripts/load-test/run.sh packets API_IMAGE WEB_IMAGE   visitors while large agenda packets are made
#   scripts/load-test/run.sh spots API_IMAGE WEB_IMAGE     the minute Pick-a-Spot reservations open
#
# Starts a city of its own with the limits from docker-stack.yml, fills it with records, measures, and removes it.
# It never touches a running site. The sizes are the environment variables at the top of packets.py and spots_rush.py.
set -euo pipefail

TEST="$1" API_IMAGE="$2" WEB_IMAGE="$3"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUN="loadtest-$$"

cleanup() {
  docker rm -f -v "$RUN-api" "$RUN-web" "$RUN-db" >/dev/null 2>&1 || true
  docker network rm "$RUN" >/dev/null 2>&1 || true
}
trap cleanup EXIT

wait_for() {
  for _ in $(seq 60); do "$@" >/dev/null 2>&1 && return; sleep 1; done
  echo "Never became ready: $*" >&2
  exit 1
}

docker network create "$RUN" >/dev/null
# Requests are limited per address, so the web server and the API believe the addresses the test gives its visitors.
SUBNET="$(docker network inspect "$RUN" --format '{{(index .IPAM.Config 0).Subnet}}')"
docker run -d --name "$RUN-db" --network "$RUN" --network-alias db --memory 512m --cpus "${DB_CPUS:-1}" \
  -e POSTGRES_DB=dockethall -e POSTGRES_USER=dockethall -e POSTGRES_PASSWORD=loadtest postgres:16-alpine \
  postgres -c shared_buffers=64MB -c work_mem=2MB -c max_connections=25 >/dev/null
wait_for docker exec "$RUN-db" pg_isready -h 127.0.0.1 -U dockethall
docker run -d --name "$RUN-api" --network "$RUN" --network-alias api --memory 1536m --memory-swap 1536m --cpus "${API_CPUS:-2}" \
  --tmpfs /tmp:size=268435456,mode=1777 -e POSTGRES_HOST=db -e POSTGRES_PORT=5432 -e POSTGRES_DB=dockethall \
  -e POSTGRES_USER=dockethall -e POSTGRES_PASSWORD=loadtest -e STORAGE_BACKEND=local -e COOKIE_SECURE=false \
  -e ALLOW_DEFAULT_ADMIN_PASSWORD=true -e ALLOW_DEV_ENCRYPTION_KEY=true -e APP_BASE_URL=http://web:8080 \
  -e TRUSTED_PROXIES="$SUBNET" -e FORWARDED_ALLOW_IPS="$SUBNET" "$API_IMAGE" >/dev/null
wait_for docker exec "$RUN-api" python3 -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/ready')"
docker run -d --name "$RUN-web" --network "$RUN" --network-alias web --memory 256m --cpus 0.5 \
  -e WEB_TRUSTED_PROXIES="$SUBNET" "$WEB_IMAGE" >/dev/null
sql() { docker exec -i "$RUN-db" psql -q -v ON_ERROR_STOP=1 -U dockethall -d dockethall "$@"; }
sql < "$HERE/city.sql"
case "$TEST" in
  packets) SCRIPT=packets.py ;;
  spots) SCRIPT=spots_rush.py; sql < "$HERE/spots.sql" ;;
  *) echo "Unknown test: $TEST" >&2; exit 2 ;;
esac

cpu_seconds() { docker exec "$RUN-$1" awk '/^usage_usec/ {print $2 / 1e6}' /sys/fs/cgroup/cpu.stat 2>/dev/null || echo 0; }
status=0 began=$SECONDS api_before="$(cpu_seconds api)" db_before="$(cpu_seconds db)"
docker run --rm --network "$RUN" --ulimit nofile=65536 -v "$HERE:/load:ro" -e PYTHONDONTWRITEBYTECODE=1 \
  -e READERS -e PACKETS -e ITEMS -e PAGES -e DOWNLOADS -e BUYERS -e ARRIVE_WITHIN -e NEIGHBOURS \
  --entrypoint python3 "$API_IMAGE" "/load/$SCRIPT" || status=$?
echo
awk -v t=$((SECONDS - began)) -v a="$api_before" -v b="$(cpu_seconds api)" -v c="$db_before" -v d="$(cpu_seconds db)" \
  'BEGIN {printf "Processors kept busy on average: API %.1f, database %.1f, over %d seconds\n", (b - a) / t, (d - c) / t, t}'
if [ "$TEST" = spots ]; then
  sql -At <<'SQL'
SELECT 'Spots held twice: ' || count(*) FROM (
  SELECT spot_id FROM spot_bookings WHERE status IN ('held', 'confirmed') GROUP BY spot_id HAVING count(*) > 1) d;
SELECT 'Spots waiting for payment in the database: ' || count(*) FROM spot_bookings b JOIN spot_orders o ON o.id = b.order_id
WHERE o.status = 'awaiting_payment' AND b.status = 'held';
SQL
fi

echo
docker inspect "$RUN-api" --format 'API restarted or killed for memory: {{.State.OOMKilled}} (running: {{.State.Running}})'
docker exec "$RUN-api" cat /sys/fs/cgroup/memory.peak /sys/fs/cgroup/memory.events 2>/dev/null |
  awk 'NR==1 {printf "API peak memory, file cache included: %d MB of 1536\n", $1/1048576} /^oom_kill / {print "Processes killed for memory: " $2}'
echo "Errors in the web server's log, by kind:"
docker logs "$RUN-web" 2>&1 | grep -oE '\[(error|crit|alert)\].*' | sed -E 's/^(\[[a-z]+\]) [0-9#]+: (\*[0-9]+ )?//; s/, client:.*//; s/excess: [0-9.]+/excess/' |
  sort | uniq -c | sort -rn | head -5
echo "Errors in the API's log, by kind:"
docker logs "$RUN-api" 2>&1 | grep -E 'Traceback|MemoryError|PoolTimeout|too many' | sort | uniq -c || true
exit "$status"
