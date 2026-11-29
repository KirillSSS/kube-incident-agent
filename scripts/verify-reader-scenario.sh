#!/usr/bin/env bash
set -euo pipefail
case ${1:-} in S01|S02|S03|S04) ;; *) echo 'Expected S01, S02, S03 or S04' >&2; exit 2;; esac
[[ ${2:-} == --inject-and-reset ]] || { echo 'Pass --inject-and-reset to opt in.' >&2; exit 2; }
cd -- "$(dirname -- "$0")/.."
scripts/experiment check
original=$(python3 tests/verify_reader_scenario.py baseline)
since=$(date -u +%Y-%m-%dT%H:%M:%S.%6N+00:00)
active=$(scripts/experiment inject "$1" --json) || { echo "$active" >&2; exit 1; }
run=$(python3 -c 'import json,sys; r=json.load(sys.stdin); assert r["state"]=="ACTIVE" and r["runId"]; print(r["runId"])' <<< "$active")
reset_owned() {
  local status
  status=$(scripts/experiment status --json) || return 1
  python3 -c 'import json,sys; s=json.load(sys.stdin); sys.exit(s["runId"] != sys.argv[1] or s["state"] != "ACTIVE")' "$run" <<< "$status" || {
    echo "Active run changed. Reconcile controller status manually." >&2
    return 1
  }
  scripts/experiment reset && scripts/experiment check
}
trap 'rc=$?; reset_owned || exit 1; exit "$rc"' EXIT
python3 tests/verify_reader_scenario.py "$1" --run "$run" --since "$since" --original "$original"
