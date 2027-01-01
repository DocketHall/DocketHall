# shellcheck shell=bash
# What the steps of e2e/a11y/tools/wcag-run.sh share. It runs each step from the repository's top folder with these set:
#   WCAG_WORK      the work folder                 WCAG_DRY_RUN   1: say what would be done, and do nothing
#   WCAG_CODE      hash of the files under test    WCAG_NO_AI     1: leave bundles for somebody else to judge
#   WCAG_PYTHON    Python 3.11 or newer            WCAG_FRESH     1: use no saved answer or recording
#   WCAG_PORT      port of the throwaway copy      WCAG_AGAIN     names of answers or samples to do again
set -euo pipefail

say() { echo "    $*"; }

# Run a command, or in a dry run only show it.
run() {
  if [ -n "$WCAG_DRY_RUN" ]; then
    local shown
    printf -v shown ' %q' "$@"
    echo "    would run:$shown"
  else
    "$@"
  fi
}

in_docker() { run e2e/a11y/tools/pdf-in-docker.sh "$WCAG_WORK" "$@"; }

# Options that pick what to do again, for pdf_changed.py
which_ones() { printf '%s\n' "--again=$WCAG_AGAIN"; [ -z "$WCAG_FRESH" ] || echo "--fresh"; }

# --- A throwaway copy of DocketHall, on 127.0.0.1 only. Everything it holds is made up.

copy_name() { echo "wcag-copy-$WCAG_PORT-$1"; }

remove_copy() {
  local part name
  for part in web api db; do
    name="$(copy_name "$part")"
    # Only what this script made: the label says so.
    [ -z "$(docker ps -aq --filter "name=^${name}\$" --filter label=dockethall-wcag)" ] || docker rm -fv "$name" >/dev/null
  done
  docker network rm "$(copy_name net)" >/dev/null 2>&1 || true
}

# Build this commit's images once, start a new copy with an empty database, and load the sample data.
start_copy() {
  local url="http://localhost:$WCAG_PORT" jar
  if [ -n "$WCAG_DRY_RUN" ]; then
    say "would build the images of this commit, and start a throwaway copy with sample data at $url"
    return
  fi
  [ "$WCAG_PORT" != 8080 ] || { echo "Port 8080 is for a city's own copy. Choose another WCAG_PORT." >&2; exit 2; }
  remove_copy
  if curl -s -o /dev/null --max-time 3 "$url/"; then
    echo "Something else answers at $url. Choose another WCAG_PORT." >&2
    exit 2
  fi
  local part
  for part in api web; do
    if ! docker image inspect "dockethall-wcag-$part:$WCAG_CODE" >/dev/null 2>&1; then
      say "building the $part image"
      # Not from the cache: the VoiceOver results say when the app was built.
      docker build -q --no-cache -t "dockethall-wcag-$part:$WCAG_CODE" "./$part" >/dev/null
    fi
  done
  local net db api
  net="$(copy_name net)" db="$(copy_name db)" api="$(copy_name api)"
  docker network create "$net" >/dev/null
  docker run -d --name "$db" --label dockethall-wcag --network "$net" --network-alias db \
    -e POSTGRES_DB=dockethall -e POSTGRES_USER=dockethall -e POSTGRES_PASSWORD=testpassword postgres:16-alpine >/dev/null
  wait_for 60 docker exec "$db" pg_isready -h 127.0.0.1 -U dockethall
  docker run -d --name "$api" --label dockethall-wcag --network "$net" --network-alias api -e APP_BASE_URL="$url" \
    -e POSTGRES_HOST=db -e POSTGRES_PORT=5432 -e POSTGRES_DB=dockethall -e POSTGRES_USER=dockethall -e POSTGRES_PASSWORD=testpassword \
    -e STORAGE_BACKEND=local -e COOKIE_SECURE=false -e ALLOW_DEFAULT_ADMIN_PASSWORD=true -e ALLOW_DEV_ENCRYPTION_KEY=true \
    -e RATE_LIMIT_ENABLED=false "dockethall-wcag-api:$WCAG_CODE" >/dev/null
  docker run -d --name "$(copy_name web)" --label dockethall-wcag --network "$net" -p "127.0.0.1:$WCAG_PORT:8080" "dockethall-wcag-web:$WCAG_CODE" >/dev/null
  wait_for 180 curl -sf "$url/api/health"
  jar="$(mktemp)"
  curl -sSf -o /dev/null -c "$jar" -H 'X-Requested-With: fetch' -H 'Content-Type: application/json' -d '{"username":"admin","password":"admin"}' "$url/api/login"
  curl -sSf -o /dev/null -b "$jar" -H 'X-Requested-With: fetch' -X POST "$url/api/backup/seed-demo"
  rm -f "$jar"
  docker exec -i "$db" psql -q -v ON_ERROR_STOP=1 -U dockethall -d dockethall < e2e/a11y/sample.sql
  say "a throwaway copy is running at $url"
}

wait_for() { # seconds command...
  local left=$1
  shift
  until "$@" >/dev/null 2>&1; do
    left=$((left - 1))
    [ "$left" -gt 0 ] || { echo "This did not become ready: $*" >&2; return 1; }
    sleep 1
  done
}

# --- One round of judging: make the bundle, have it judged, keep the answers.

# judge_round <bundle> <make> <score>
# <make> <folder> writes batch1, batch2 ... and key.json there, or no key.json when there is nothing to judge.
# <score> <folder> <who judged> keeps the answers that count. It ends with 3 when some do not.
# Bash does not stop at a failing command in here (see "set -e" in its manual), so each one says what happens then.
# An unfinished round goes on where it stopped, unless the code under test has changed.
judge_round() {
  local bundle=$1 make=$2 score=$3 status=0
  if [ -n "$WCAG_DRY_RUN" ]; then
    "$make" "$bundle.new"
    say "would start a fresh AI judge for each folder in $bundle, unless there is nothing new, and say first how many"
    "$score" "$bundle" "<the judge>"
    return
  fi
  if [ -d "$bundle" ] && [ "$(cat "$bundle/code")" != "$WCAG_CODE" ]; then put_away "$bundle"; fi
  if [ ! -d "$bundle" ]; then
    rm -rf "$bundle.new"
    mkdir -p "$bundle.new"
    "$make" "$bundle.new" || return 1
    [ -e "$bundle.new/key.json" ] || { rm -rf "$bundle.new"; say "Nothing new to judge."; return 0; }
    echo "$WCAG_CODE" > "$bundle.new/code"
    mv "$bundle.new" "$bundle"
  fi
  "$WCAG_PYTHON" e2e/a11y/tools/wcag_judges.py run "$bundle" ${WCAG_NO_AI:+--no-ai} || return $?
  local judge
  judge="$("$WCAG_PYTHON" e2e/a11y/tools/wcag_judges.py names "$bundle")" || return 1
  "$score" "$bundle" "$judge" || status=$?
  # With 3 the next try needs new judges, so this round is over too.
  case "$status" in 0|3) put_away "$bundle" ;; esac
  return "$status"
}

put_away() { mkdir -p "$WCAG_WORK/old" && mv "$1" "$WCAG_WORK/old/$(basename "$1")-$(date +%Y%m%d-%H%M%S)"; }
