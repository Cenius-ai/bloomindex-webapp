# Installing BloomIndex

BloomIndex is one Python file plus a console-script entry point. It needs no
database, no service, no environment file and no network access.

## Prerequisites (already on the machine — install these yourself)

| Requirement | Why | Check |
| --- | --- | --- |
| Python 3.9 or newer | Runs BloomIndex | `python3 --version` |
| pip for that Python | Installs the console script | `python3 -m pip --version` |
| A terminal at least 80 columns wide | Every line BloomIndex prints fits 80 | — |

No compilers, `libsqlite3`, Docker, Node or system packages are required. Do not
`sudo apt-get install` anything for BloomIndex — nothing outside pip is used.

## Step 1 — install dependencies and the console script

```sh
bash install.sh
```

What it does, in order:

1. `python3 -m pip install --upgrade pip setuptools wheel` — pip 22.x silently
   fails modern editable installs, so tooling is upgraded first.
2. `python3 -m pip install -r requirements.txt` — the only dependency is the test
   runner (`pytest`); the tool itself is standard library only.
3. `python3 -m pip install --no-build-isolation -e .` — installs this directory as
   the `bloomindex` command.
4. `python3 -c "import bloomindex; ..."` — a self-check that the package imports
   and all 30 bloom sources validate.

The script is idempotent (re-running is safe) and it **exits**; it never starts a
daemon. If you prefer not to install anything, skip this step entirely:
`python3 bloomindex.py ...` runs exactly the same code from the repository.

## Step 2 — create the note store (or seed the demo history)

The store is created automatically on the first note command — there is no
migration step and no configuration file:

```sh
bloomindex note list            # creates ~/.bloomindex/store.json, prints the empty state
```

To see a fully populated history instead (three inspection notes across two
hives, written into a throw-away relative directory):

```sh
export BLOOMINDEX_HOME=./bloomindex-demo
sh demo.sh
```

`demo.sh` rebuilds `./.demo-store` on every run, so it never prompts and never
accumulates duplicates. Unset `BLOOMINDEX_HOME` (or set it back to
`~/.bloomindex`) when you are done.

## Step 3 — run it

```sh
bloomindex --help
bloomindex calendar
bloomindex bloom --date 2024-06-15
bloomindex note add --hive H1 --label "Back garden" --body "Calm colony, laying queen"
bloomindex note list --show-links
```

There is no server and no port: every command is a short-lived process that
reads the bundled dataset and, for note commands, the JSON store.

Point the store elsewhere with `--data-dir PATH` or `BLOOMINDEX_HOME`:

```sh
BLOOMINDEX_HOME=/srv/beekeeping bloomindex note list
bloomindex --data-dir ./apiary-2024 note list
```

## Step 4 — run the tests

```sh
python3 -m pytest
```

50 tests, no network, no fixtures outside the repository.

## Uninstalling

```sh
python3 -m pip uninstall bloomindex   # removes the command only
rm -rf ~/.bloomindex                  # removes the note store (your inspection history)
```

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `bloomindex: command not found` | The console script is not on `PATH`. Use `python3 bloomindex.py ...`, or re-run `bash install.sh` and check `python3 -m site --user-base`. |
| `error: ... was written by a newer BloomIndex (schema N ...)` (exit 3) | The store was written by a newer release. Upgrade BloomIndex, or point `--data-dir` at another directory. The file is deliberately left untouched. |
| `warning: ... store.json was unreadable (...); moved it to store.json.bak` | BloomIndex backed up the unreadable file and started an empty store. The old file is preserved as `store.json.bak` next to it. |
| `error: invalid date "..."` (exit 2) | Dates are ISO `YYYY-MM-DD`, and must exist in the calendar. |
| Output mixes columns on a narrow terminal | Widen to 80 columns; the grid is fixed-width by design. |
| A note is missing after a delete | Deletes are immediate and permanent (single-user tool, no undo). |
