#!/usr/bin/env bash
# BloomIndex end-to-end demo. Non-interactive, offline, no prompts.
# It seeds a throw-away store in ./.demo-store (deleted and rebuilt each run, so
# it is idempotent) and then exercises every command, including the error and
# empty states. Exit code 0 means every command behaved as advertised.
set -uo pipefail
cd "$(dirname "$0")"

if command -v bloomindex >/dev/null 2>&1; then
  BI=(bloomindex)
else
  BI=(python3 bloomindex.py)
fi

export BLOOMINDEX_HOME="${BLOOMINDEX_DEMO_HOME:-.demo-store}"
rm -rf "$BLOOMINDEX_HOME"
fail=0

banner() {
  printf '\n============================================================\n'
  printf '%s\n' "$1"
  printf '============================================================\n'
}

run() {
  printf '\n$ bloomindex %s\n' "$*"
  "${BI[@]}" "$@"
  local code=$?
  if [ "$code" -ne 0 ]; then
    printf 'demo: unexpected exit %s from: bloomindex %s\n' "$code" "$*" >&2
    fail=1
  fi
}

expect_exit() {
  local want="$1"
  shift
  printf '\n$ bloomindex %s\n' "$*"
  "${BI[@]}" "$@"
  local code=$?
  if [ "$code" -ne "$want" ]; then
    printf 'demo: expected exit %s, got %s from: bloomindex %s\n' "$want" "$code" "$*" >&2
    fail=1
  else
    printf '(exit %s as documented)\n' "$code"
  fi
}

banner "BloomIndex demo - temperate Northern Hemisphere, offline, single user"
printf 'store: %s/store.json (throw-away, rebuilt on every demo run)\n' "$BLOOMINDEX_HOME"

run --version

banner "1. Source lookup - one plant in detail, then a Latin-fragment match"
run source lavender
run source apis

banner "2. The whole reference set (alphabetical, 30 sources)"
run source

banner "3. The twelve-month bloom calendar"
run calendar

banner "4. A window that wraps the new year appears in December and in January"
run calendar --month 12
run calendar --month 1

banner "5. What is in bloom on a summer day (nectar first, then pollen only)"
run bloom --date 2024-06-15

banner "6. A day when nothing is in bloom (the empty state)"
run bloom --date 2024-01-05

banner "7. Capture inspection notes - bloom links are derived from the date"
run note add --hive H1 --label "Back garden" --date 2024-06-15 \
  --body "Calm colony, laying queen, two frames of capped brood, no mites on the board."
run note add --hive H2 --label "Orchard hedge" --date 2024-05-20 \
  --body "Small cast swarm hived last week, drawing comb on foundation."
run note add --hive H1 --date 2024-01-05 \
  --body "Winter check: cluster tight, plenty of stores, no brood yet."

banner "8. Review the inspection history"
run note list
run note list --show-links --hive H1
run note list --by-hive
run note list --hive H1 --from 2024-06-01 --to 2024-06-30

banner "9. Delete a note by id"
run note delete 2

banner "10. Errors are one line on stderr with a documented exit code"
expect_exit 2 bloom --date 2024-02-30
expect_exit 2 calendar --month 13
expect_exit 2 note delete 99
expect_exit 2 note add --hive H1 --body ""
expect_exit 2 source --nonsense

banner "11. Machine-readable mode for scripting"
run bloom --date 2024-06-15 --json

banner "12. Final store contents"
run note list --by-hive
printf '\nstore file %s/store.json:\n' "$BLOOMINDEX_HOME"
cat "$BLOOMINDEX_HOME/store.json"

printf '\n============================================================\n'
if [ "$fail" -ne 0 ]; then
  printf 'DEMO FAILED - see the messages above.\n' >&2
  exit 1
fi
printf 'Demo finished: every command exited as documented.\n'
printf 'Try it yourself: bloomindex --help\n'
