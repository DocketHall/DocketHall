#!/usr/bin/env bash
# Imports downloaded artifacts from .github/workflows/wcag-suite.yml into $WCAG_WORK and the repo,
# so a maintainer can run fresh blind AI judges locally, score answers against planted faults,
# publish results, and pass `scripts/wcag-run.sh all --check`.
#
#   scripts/wcag-import-ci.sh <artifact-dir>
#
# Expected subdirectories inside <artifact-dir> (each optional):
#   a11y-non-ai-results/   voiceover-results.json, heard/, pdf_keyboard_answers.json, WCAG_RESULTS.md
#   a11y-scoring-bundle/   commit.txt, manifest.json, web-results/, samples/, layout/, matterhorn/,
#                          recording/, mac-keys/, and */key.json
#   a11y-judge-batches/    */batch*/ folders (with instructions.md, items.txt, and completed answers.json)
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

[ $# -eq 1 ] || { echo "usage: $0 <artifact-dir>" >&2; exit 2; }
SRC="$(cd "$1" && pwd)"
export WCAG_WORK="${WCAG_WORK:-$HOME/wcag-testing}"
mkdir -p "$WCAG_WORK/done"
WCAG_WORK="$(cd "$WCAG_WORK" && pwd)"
case "$WCAG_WORK/" in "$PWD"/*) echo "WCAG_WORK must be outside the repository." >&2; exit 2 ;; esac

imported=0

# 1. Non-AI results go straight into the repo locations expected by wcag_gate.py and publish steps.
NONAI="$SRC/a11y-non-ai-results"
if [ -d "$NONAI" ]; then
  if [ -f "$NONAI/voiceover-results.json" ]; then
    cp "$NONAI/voiceover-results.json" e2e/voiceover/results.json
    echo "Imported e2e/voiceover/results.json"
    imported=$((imported + 1))
  fi
  if [ -d "$NONAI/heard" ]; then
    mkdir -p e2e/voiceover/pdf/heard
    cp -r "$NONAI/heard/." e2e/voiceover/pdf/heard/
    echo "Imported e2e/voiceover/pdf/heard/"
    imported=$((imported + 1))
  fi
  if [ -f "$NONAI/pdf_keyboard_answers.json" ]; then
    cp "$NONAI/pdf_keyboard_answers.json" e2e/a11y/pdf_keyboard_answers.json
    echo "Imported e2e/a11y/pdf_keyboard_answers.json"
    imported=$((imported + 1))
  fi
  if [ -f "$NONAI/WCAG_RESULTS.md" ]; then
    mkdir -p "$WCAG_WORK/report"
    cp "$NONAI/WCAG_RESULTS.md" "$WCAG_WORK/report/WCAG_RESULTS.md"
    echo "Imported $WCAG_WORK/report/WCAG_RESULTS.md"
    imported=$((imported + 1))
  fi
fi

# 2. Scoring bundle (raw outputs and key.json files) goes into $WCAG_WORK.
SCORE="$SRC/a11y-scoring-bundle"
if [ -d "$SCORE" ]; then
  [ -f "$SCORE/commit.txt" ] && cp "$SCORE/commit.txt" "$WCAG_WORK/ci-commit.txt"
  [ -f "$SCORE/manifest.json" ] && cp "$SCORE/manifest.json" "$WCAG_WORK/ci-manifest.json"
  for dir in web-results samples recording mac-keys; do
    if [ -d "$SCORE/$dir" ]; then
      rm -rf "${WCAG_WORK:?}/$dir"
      cp -r "$SCORE/$dir" "$WCAG_WORK/$dir"
      echo "Imported $WCAG_WORK/$dir"
      imported=$((imported + 1))
    fi
  done
  if [ -d "$SCORE/layout" ]; then
    for sub in planted planted-seen seen; do
      if [ -d "$SCORE/layout/$sub" ]; then
        rm -rf "${WCAG_WORK:?}/$sub"
        cp -r "$SCORE/layout/$sub" "$WCAG_WORK/$sub"
        echo "Imported $WCAG_WORK/$sub"
        imported=$((imported + 1))
      fi
    done
  fi
  if [ -d "$SCORE/matterhorn" ]; then
    mkdir -p "$WCAG_WORK/matterhorn"
    for f in verapdf.json planted.json; do
      if [ -f "$SCORE/matterhorn/$f" ]; then
        cp "$SCORE/matterhorn/$f" "$WCAG_WORK/matterhorn/$f"
        echo "Imported $WCAG_WORK/matterhorn/$f"
        imported=$((imported + 1))
      fi
    done
  fi
  for name in web-bundle pdf-bundle heard-bundle reflow-bundle matterhorn-bundle; do
    if [ -f "$SCORE/$name/key.json" ]; then
      mkdir -p "$WCAG_WORK/$name"
      cp "$SCORE/$name/key.json" "$WCAG_WORK/$name/key.json"
      echo "Imported $WCAG_WORK/$name/key.json"
      imported=$((imported + 1))
    fi
  done
fi

# 3. Blind judge batches (including completed answers.json files) merge into $WCAG_WORK/<bundle>/.
JUDGE="$SRC/a11y-judge-batches"
pending=0
answered=0
if [ -d "$JUDGE" ]; then
  for name in web-bundle pdf-bundle heard-bundle reflow-bundle matterhorn-bundle; do
    [ -d "$JUDGE/$name" ] || continue
    for b in "$JUDGE/$name"/batch*; do
      [ -d "$b" ] || continue
      bname="$(basename "$b")"
      mkdir -p "$WCAG_WORK/$name/$bname"
      cp -r "$b/." "$WCAG_WORK/$name/$bname/"
      if [ -f "$WCAG_WORK/$name/$bname/answers.json" ]; then
        answered=$((answered + 1))
      else
        pending=$((pending + 1))
      fi
      imported=$((imported + 1))
    done
  done
fi

if [ "$imported" -eq 0 ]; then
  echo "No recognized CI artifact folders found in $SRC." >&2
  exit 2
fi

echo ""
echo "Import complete ($answered answered batch(es), $pending pending batch(es))."
if [ -f "$WCAG_WORK/ci-commit.txt" ]; then
  ci_sha="$(cat "$WCAG_WORK/ci-commit.txt")"
  head_sha="$(git rev-parse HEAD)"
  echo "CI artifact commit: $ci_sha"
  if [ "$ci_sha" != "$head_sha" ]; then
    echo "NOTE: Current HEAD ($head_sha) differs from the CI artifact commit."
  fi
fi
if [ "$pending" -gt 0 ]; then
  echo "Next: judge the $pending pending batch(es) in $WCAG_WORK/*-bundle/batch*/ (write answers.json in each), then re-run scripts/wcag-run.sh to score and publish."
else
  echo "Next: run scripts/wcag-run.sh all --only web-20-judge (or the relevant step) to score/settle, publish, and verify with: scripts/wcag-run.sh all --check"
fi
