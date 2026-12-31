#!/usr/bin/env bash
# Tests DocketHall against every WCAG 2.2 Level A and AA criterion, web pages and PDFs, and writes the results.
#
#   e2e/a11y/tools/wcag-run.sh [web|pdf|all]                 the whole job. Run it again to go on where it stopped
#   e2e/a11y/tools/wcag-run.sh [web|pdf|all] --check         only say whether the saved results allow a release. Seconds; no AI, no VM
#   e2e/a11y/tools/wcag-run.sh [web|pdf|all] --list          the steps
#
#   --only <step>     one step, such as web-20-judge, even if it is done
#   --dry-run         show what each step would do, and what is missing for it
#   --no-ai           stop at each AI step and leave its folders ready for a person or another agent
#   --fresh           use no saved answer or recording: judge and record everything again
#   --again "<names>" judge or record these again: a PDF sample such as memo.pdf, or the number of a web answer
#
# Pages and PDFs that did not change keep their answers and recordings. e2e/a11y/RUNNING.md says when to run this, how
# long it takes, what it needs and how to add a step. Settings: WCAG_WORK, WCAG_PORT (8123), WCAG_JUDGE_MODEL,
# WCAG_JUDGE_JOBS (3), WCAG_JUDGED_BY, TART, VOICEOVER_VM.
#
# Exit: 0 every criterion passed or does not apply, for the commit as it stands. 1 something fails or is out of date.
# 2 something is missing, or the command was wrong. 3 everything passed, and the results must be committed.
# 4 folders wait for a judge (--no-ai).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../../.."

stop() { echo "$*" >&2; exit 2; }
part="" only="" mode=run
export WCAG_DRY_RUN="" WCAG_NO_AI="" WCAG_FRESH="" WCAG_AGAIN=""
while [ $# -gt 0 ]; do
  case "$1" in
    web|pdf|all) part=$1 ;;
    --only) only="${2:?--only needs the name of a step}"; shift ;;
    --again) WCAG_AGAIN="${2:?--again needs names}"; shift ;;
    --dry-run) WCAG_DRY_RUN=1 ;;
    --no-ai) WCAG_NO_AI=1 ;;
    --fresh) WCAG_FRESH=1 ;;
    --check) mode=check ;;
    --list) mode=list ;;
    -h|--help) sed -n '2,/^set -/p' "$0" | sed '$d; s/^# \{0,1\}//'; exit 0 ;;
    *) stop "Unknown: $1. See --help." ;;
  esac
  shift
done
[ -n "$part" ] || part="${only%%-*}"
[ -n "$part" ] || part=all

WCAG_PYTHON=""
for name in "${PYTHON:-python3}" python3.15 python3.14 python3.13 python3.12 python3.11; do
  if command -v "$name" >/dev/null && "$name" -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then WCAG_PYTHON="$name"; break; fi
done
[ -n "$WCAG_PYTHON" ] || stop "Python 3.11 or newer is missing."
export WCAG_PYTHON
gate() { "$WCAG_PYTHON" e2e/a11y/tools/wcag_gate.py "$@"; }

if [ "$mode" = check ]; then
  if gate check "$part"; then exit 0; else exit 1; fi
fi

parts=("$part")
[ "$part" != all ] || parts=(web pdf)
steps=()
for one in "${parts[@]}"; do
  for file in "e2e/a11y/tools/wcag-step-$one-"*.sh; do
    name="${file#e2e/a11y/tools/wcag-step-}"
    steps+=("${name%.sh}")
  done
done
about() { sed -n "s/^# $2: *//p" "e2e/a11y/tools/wcag-step-$1.sh"; }
if [ "$mode" = list ]; then
  for step in "${steps[@]}"; do printf '%-18s %s (%s)\n' "$step" "$(about "$step" does)" "$(about "$step" time)"; done
  exit 0
fi
[ -z "$only" ] || [ -e "e2e/a11y/tools/wcag-step-$only.sh" ] || stop "There is no step $only. See --list."

# Docker on a Mac cannot see files under /tmp, so this is in the home folder.
export WCAG_WORK="${WCAG_WORK:-$HOME/wcag-testing}" WCAG_PORT="${WCAG_PORT:-8123}" TART="${TART:-tart}" VOICEOVER_VM="${VOICEOVER_VM:-voiceover}"
[ "$WCAG_PORT" != 8080 ] || stop "Port 8080 is for a city's own copy. Choose another WCAG_PORT."
mkdir -p "$WCAG_WORK/done"
WCAG_WORK="$(cd "$WCAG_WORK" && pwd)"
case "$WCAG_WORK/" in "$PWD"/*) stop "WCAG_WORK must be outside the repository." ;; esac

# Is what a step needs here? Says what is missing.
missing() { # step
  local need
  for need in $(about "$1" needs); do
    case "$need" in
      docker) docker info >/dev/null 2>&1 || echo "Docker is not running." ;;
      node) command -v node >/dev/null || echo "Node.js is missing." ;;
      claude) [ -n "$WCAG_NO_AI" ] || command -v claude >/dev/null || echo "Claude Code (claude) is missing. Install it and sign in, or use --no-ai." ;;
      vm) "$TART" list --quiet --source local 2>/dev/null | grep -qx "$VOICEOVER_VM" \
        || echo "The virtual machine $VOICEOVER_VM is missing, or Tart is. See e2e/a11y/PDF_TESTING.md, step 4, and set TART and TART_HOME if needed." ;;
      *) echo "Step $1 needs $need, which e2e/a11y/tools/wcag-run.sh does not know." ;;
    esac
  done
}

# A step whose results are a part of their own in e2e/a11y/tools/wcag_gate.py names it in "# code:".
code_of() { local own; own="$(about "$1" code)"; gate code "${own:-${1%%-*}}"; }
is_done() { [ "$(cat "$WCAG_WORK/done/$1" 2>/dev/null)" = "$(code_of "$1")" ]; }

# --- What there is to do. Everything missing is said now, not after an hour.
todo=() lacks=""
for step in "${steps[@]}"; do
  if [ -n "$only" ]; then
    if [ "$step" = "$only" ]; then todo+=("$step"); break; fi
    [ -n "$WCAG_DRY_RUN" ] || [ "${step%%-*}" != "${only%%-*}" ] || is_done "$step" || stop "Run $step before $only: it has not finished for these files."
  elif [ -n "$WCAG_DRY_RUN" ] || ! is_done "$step"; then
    todo+=("$step")
  else
    echo "$step: done already"
  fi
done
for step in ${todo[@]+"${todo[@]}"}; do
  found="$(missing "$step")"
  [ -z "$found" ] || lacks="$lacks$(printf '%s\n' "$found" | sed "s/^/  $step: /")"$'\n'
done
if [ -n "$lacks" ]; then
  printf 'Missing:\n%s' "$lacks" >&2
  [ -n "$WCAG_DRY_RUN" ] || exit 2
fi
unclean="$(gate unclean "$part")"
if [ -n "$unclean" ]; then
  printf 'Commit these first, because the results name the commit they came from:\n%s\n' "$unclean" >&2
  [ -n "$WCAG_DRY_RUN" ] || exit 2
fi

if [ -z "$WCAG_DRY_RUN" ]; then
  mkdir "$WCAG_WORK/running" 2>/dev/null || stop "Another run is using $WCAG_WORK. If none is, delete the folder $WCAG_WORK/running."
  trap 'rmdir "$WCAG_WORK/running"' EXIT
fi

for step in ${todo[@]+"${todo[@]}"}; do
  echo "$step: $(about "$step" does) ($(about "$step" time))"
  WCAG_CODE="$(code_of "$step")"
  export WCAG_CODE
  began=$(date +%s) status=0
  bash "e2e/a11y/tools/wcag-step-$step.sh" || status=$?
  [ -z "$WCAG_DRY_RUN" ] || continue
  took=$(( $(date +%s) - began ))
  echo "$(date '+%F %T') $step exit $status after ${took}s" >> "$WCAG_WORK/times.txt"
  if [ "$status" -ne 0 ]; then
    echo "$step stopped after ${took}s. Run the same command again to go on from here." >&2
    [ "$status" -eq 4 ] || status=1
    exit "$status"
  fi
  [ "$(code_of "$step")" = "$WCAG_CODE" ] || stop "Files under test changed during $step, so it does not count. Commit them and run this again."
  echo "$WCAG_CODE" > "$WCAG_WORK/done/$step"
  echo "$step: finished after ${took}s"
done
[ -z "$WCAG_DRY_RUN$only" ] || exit 0

echo "The result documents are in $WCAG_WORK/report."
gate results "$part" || exit 1
if [ -n "$(git status --porcelain)" ]; then
  echo "Commit the changed files, then run: e2e/a11y/tools/wcag-run.sh $part --check"
  exit 3
fi
