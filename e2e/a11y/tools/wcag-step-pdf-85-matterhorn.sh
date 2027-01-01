#!/usr/bin/env bash
# does: Tests every kind of PDF against each condition of the Matterhorn Protocol 1.1, and writes e2e/a11y/matterhorn/RESULTS.md
# needs: docker claude
# time: 3 minutes when no sample changed; 15 for all (estimate)
# code: matterhorn
source e2e/a11y/tools/wcag-lib.sh
HERE="$WCAG_WORK/matterhorn"
# veraPDF's own faulty files, CC BY 4.0. This commit, so that the proof stays the same.
CORPUS=https://github.com/veraPDF/veraPDF-corpus CORPUS_AT=bb75f4f0073d9350dfd058c0162a367e6fadf25e
# The same veraPDF that CI uses
VERAPDF="verapdf/cli:v1.30.4@sha256:63368707c56282f201d51c04b6697e0f25ba80fae48a855955cecb31512f2d88"

get_corpus() {
  [ "$(git -C "$HERE/corpus" rev-parse HEAD 2>/dev/null)" != "$CORPUS_AT" ] || return 0
  rm -rf "$HERE/corpus"
  git init -q "$HERE/corpus"
  git -C "$HERE/corpus" sparse-checkout set PDF_UA-1
  git -C "$HERE/corpus" fetch -q --depth 1 --filter=blob:none "$CORPUS" "$CORPUS_AT"
  git -C "$HERE/corpus" checkout -q FETCH_HEAD
}
validate() { # report, then the folders to read
  local out=$1 mounts=() folder
  shift
  for folder in "$@"; do mounts+=(-v "$HERE/$folder:/data/$folder:ro"); done
  # It ends with an error when a file fails, as the planted ones must. The report step reads what it wrote.
  docker run --rm --network none "${mounts[@]}" "$VERAPDF" --flavour ua1 --format json --success --maxfailuresdisplayed 1 --recurse /data > "$HERE/$out" || true
  [ -s "$HERE/$out" ] || { echo "veraPDF wrote nothing for $out" >&2; return 1; }
}
make() {
  local again=() option
  while read -r option; do again+=("$option"); done < <(which_ones)
  in_docker matterhorn.py bundle /work --out "/work/$(basename "$1")" "${again[@]}"
}
score() { in_docker matterhorn.py score /work --out "/work/$(basename "$1")" --judge "$2" --date "$(date +%F)"; }

in_docker matterhorn.py files /work
run get_corpus
run validate verapdf.json samples
run validate planted.json corpus/PDF_UA-1 planted
judge_round "$WCAG_WORK/matterhorn-bundle" make score
in_docker matterhorn.py report /work
run "$WCAG_PYTHON" e2e/a11y/tools/wcag_gate.py record matterhorn --date "$(date +%F)"
in_docker matterhorn.py refused /work
