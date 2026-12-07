# Using BloomIndex

Five subcommands, one bundled dataset, one local JSON store. Every example below
is copy-pasteable and exits 0.

## 1. `source` — the reference set

```console
$ bloomindex source
$ bloomindex source lavender
$ bloomindex source apis
```

* No query lists all 30 sources alphabetically on one aligned grid: name, Latin
  name, bloom window, nectar value (N), pollen value (P), pollen colour.
* A query matches a partial common name, a partial Latin name or the source id,
  and prints the full record for every match: window plus its length in days,
  pollen colour, nectar and pollen values out of 5, and the beekeeper's field
  note.
* No match prints `no source matches "<query>"` and three example queries; the
  exit code is 0 because an empty search is not an error.
* `N = 0` means a pollen-only source: bees collect the pollen, there is no nectar
  reward worth the trip (hazel, alder, poppy).

## 2. `calendar` — the forage year

```console
$ bloomindex calendar
$ bloomindex calendar --month 6
$ bloomindex calendar --month 12
```

* The full calendar prints twelve month blocks; each block lists every source
  whose bloom window overlaps that month, with its start and end dates.
* `--month N` prints a single month in detail: every field for every source in
  bloom that month.
* Windows may wrap the new year. Mahonia (`Nov 20 - Jan 02`) appears in both the
  December and the January block, marked `wraps the new year`.
* A month with nothing in bloom prints one line and points at the nearest month
  that has sources.
* `--month 13` prints one line on stderr and exits 2.

## 3. `bloom` — one date

```console
$ bloomindex bloom                      # today
$ bloomindex bloom --date 2024-06-15
$ bloomindex bloom --date 2024-01-05    # nothing in bloom: empty state, exit 0
$ bloomindex bloom --date 2024-02-30    # impossible date: one line, exit 2
```

The answer is split into **nectar sources** sorted by nectar value (ties broken
by pollen value, then name) and **pollen-only sources**, and closes with a status
line such as:

```
10 sources in bloom - 9 offering nectar - 1 pollen only
```

Use the same flags with `--json` for scripting:

```sh
bloomindex bloom --date 2024-06-15 --json | jq '.nectar_sources[0].common_name'
```

## 4. `note add` — capture an inspection

```sh
bloomindex note add --hive H1 --label "Back garden" \
  --date 2024-06-15 --body "Calm colony, laying queen, two frames of capped brood."
```

* `--hive` is normalised to upper case (`h1` becomes `H1`). The first note for an
  id registers the hive with `--label` (defaulting to the id), so there is no
  separate hive-creation command; later notes reuse it.
* `--date` defaults to today and must be ISO `YYYY-MM-DD`.
* The note is written atomically, then echoed with the bloom sources active on
  that date (derived at read time, so they can never go stale).
* A date with nothing in bloom still saves the note and states `0 sources linked`.
* An empty `--body`, an impossible date, or an unwritable data directory prints
  one line on stderr, exits 2, and writes nothing.

## 5. `note list` / `note delete` — the inspection history

```console
$ bloomindex note list
$ bloomindex note list --hive H1 --from 2024-06-01 --to 2024-06-30
$ bloomindex note list --by-hive
$ bloomindex note list --show-links
$ bloomindex note delete 3
```

* Notes print newest first with id, date, hive, hive label, body excerpt and the
  number of linked bloom sources.
* `--hive`, `--from` and `--to` filter; a reversed range is rejected with exit 2.
* `--by-hive` prints one row per hive with its note count and last inspection
  date.
* `--show-links` expands each note's linked source names beneath it.
* `note delete ID` removes one note and rewrites the store; an unknown id prints
  `no note has id N` and exits 2 with the store untouched.

## Recipes

**A weekly inspection routine.**

```sh
bloomindex bloom                                   # what is flowing right now?
bloomindex note add --hive H1 --body "Queen seen, added a super"
bloomindex note list --hive H1 --from 2024-06-01   # this month so far
```

**Planning next spring's planting.** Read the lean months and pick sources that
fill them:

```sh
bloomindex calendar --month 2
bloomindex source willow
bloomindex source hazel
```

**Reviewing a mentee's records against the forage.** Take their store file and
read the links:

```sh
bloomindex --data-dir ./mentee-apiary note list --show-links --by-hive
```

**Scripting.** Every command takes `--json` and sends diagnostics to stderr:

```sh
bloomindex note list --json | jq '[.notes[] | {id, date, hive: .hive_label}]'
```

## Where the data lives

`~/.bloomindex/store.json`, or `$BLOOMINDEX_HOME/store.json`, or
`<--data-dir>/store.json`. It holds `schema_version`, `next_note_id`, the
registered `hives` and the `notes`. Keep it in a backup directory you already
sync; it is small, plain JSON and safe to read from another tool.
