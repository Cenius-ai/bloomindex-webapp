#!/usr/bin/env python3
"""BloomIndex - a pollen and nectar calendar for beekeepers.

BloomIndex is a single-file, standard-library-only command line tool for the
temperate Northern Hemisphere. It answers the three questions a beekeeper asks
all season: what is in bloom this month, what is in bloom on one particular day,
and what was in bloom when I last opened a hive. Hive inspection notes are kept
in a small local JSON file that is written atomically.

Committed design direction for this build
-----------------------------------------
  archetype    : cli
  style family : calm-precise
  accent       : oklch(0.58 0.12 203)  ==  #008e9a
  type         : system monospace, one ramp (no second face, no icons)
  density      : compact (a single blank line between blocks, never two)
  surface      : terminal dark
  signature    : aligned columns, one accent for the primary status line, and
                 no colour-only signal anywhere

BloomIndex never emits ANSI colour, because transcripts, diffs and redirects
must stay readable in a monochrome terminal. The accent therefore lives in the
one primary-status line of each view (the "N sources in bloom" summary) and is
carried by words and position as well as by ink: nothing here can be read only
because of its colour. Rules are ASCII so the bytes are identical everywhere.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import textwrap
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

__version__ = "1.0.0"

SCHEMA_VERSION = 1
STORE_FILENAME = "store.json"
BACKUP_SUFFIX = ".bak"
DEFAULT_DATA_DIR = Path.home() / ".bloomindex"

OUTPUT_WIDTH = 80
RULE_HEAVY = "="
RULE_LIGHT = "-"

# One grid, reused verbatim by every view (calm-precise: reuse, never reinvent).
COL_NAME = 17
COL_LATIN = 23
COL_WINDOW = 13
COL_VALUE = 2
COL_COLOR = 13

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_SCHEMA = 3

MONTH_NAMES = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)
MONTH_ABBR = (
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
)

# A leap year is used for every window calculation so a 02-29 end date is a real
# day: windows are month-day pairs and therefore year-agnostic.
WINDOW_YEAR = 2000


class CliError(Exception):
    """A user-facing failure: one line on stderr plus a specific exit code."""

    def __init__(self, message: str, code: int = EXIT_USAGE) -> None:
        super().__init__(message)
        self.message = message
        self.code = code


# ---------------------------------------------------------------------------
# Reference data: the bundled temperate Northern Hemisphere bloom set.
#
# Every row is (id, common_name, latin_name, bloom_start, bloom_end,
# pollen_color, nectar_value, pollen_value, field_note).
# bloom_start / bloom_end are "MM-DD" and may wrap the calendar year.
# nectar_value 0 means "pollen only": no nectar reward for a honeybee.
# ---------------------------------------------------------------------------

RAW_SOURCES: tuple[tuple[str, str, str, str, str, str, int, int, str], ...] = (
    ("alder", "Alder", "Alnus glutinosa", "02-01", "03-31", "yellow-green", 0, 3,
     "Catkins are the season's first big pollen haul; bees work them on any mild "
     "afternoon."),
    ("apple", "Apple", "Malus domestica", "04-10", "05-20", "pale yellow", 5, 4,
     "One mature tree can feed a nucleus; orchard blossom is dependable nectar."),
    ("blackberry", "Blackberry", "Rubus fruticosus", "06-01", "08-10", "pale grey", 5, 4,
     "The hedgerow bramble is the backbone of the mid-summer flow."),
    ("blackthorn", "Blackthorn", "Prunus spinosa", "03-20", "04-20", "off-white", 4, 4,
     "Sloe blossom opens before the leaves; a hard frost can end the flow overnight."),
    ("borage", "Borage", "Borago officinalis", "06-01", "09-15", "blue-grey", 5, 3,
     "Self-seeds every year and refills its nectaries within minutes of a visit."),
    ("cornflower", "Cornflower", "Centaurea cyanus", "06-01", "08-20", "blue-grey", 3, 3,
     "Sow a wildflower strip; a steady pollen top-up through a dry July."),
    ("crocus", "Crocus", "Crocus vernus", "02-10", "03-25", "orange", 2, 4,
     "First orange pollen of the year; foraged from about 6 degrees upwards."),
    ("dandelion", "Dandelion", "Taraxacum officinale", "03-15", "05-31", "orange-yellow", 4, 4,
     "A whole spring's brood rearing rests on dandelion and willow."),
    ("goldenrod", "Goldenrod", "Solidago virgaurea", "07-20", "10-05", "golden", 4, 5,
     "Late pollen for the winter bees, flowering just as the days shorten."),
    ("hazel", "Hazel", "Corylus avellana", "01-20", "03-15", "pale yellow", 0, 4,
     "Catkins dust pollen onto the cluster; there is no nectar worth the trip."),
    ("heather", "Heather", "Calluna vulgaris", "08-01", "09-25", "white-grey", 4, 4,
     "Late-summer heather honey sets jelly-tight; move hives to the moor if you can."),
    ("balsam", "Himalayan balsam", "Impatiens glandulifera", "07-01", "09-20", "white", 5, 2,
     "Enormous nectar yield from river banks, but it is invasive: never spread seed."),
    ("horse-chestnut", "Horse chestnut", "Aesculus hippocastanum", "05-01", "06-05", "dark red", 4, 4,
     "Candle blossom gives a quick, heavy flow and a dark red pollen load."),
    ("sedum", "Ice plant", "Sedum spectabile", "08-15", "10-10", "pale green", 4, 3,
     "Autumn sedum is a bee and butterfly magnet when little else is open."),
    ("ivy", "Ivy", "Hedera helix", "09-10", "11-05", "yellow-green", 5, 4,
     "The last dependable nectar flow before the winter cluster forms."),
    ("knotweed", "Knotweed", "Fallopia japonica", "08-10", "09-30", "cream", 3, 2,
     "Japanese knotweed gives a strong flow, but it is invasive: report it, never spread it."),
    ("lavender", "Lavender", "Lavandula angustifolia", "06-10", "08-10", "violet-grey", 5, 2,
     "Drought-proof nectar in high summer; a lavender hedge pays for itself."),
    ("lime", "Lime", "Tilia cordata", "06-20", "07-25", "pale yellow", 5, 3,
     "Small-leaved lime (linden): the hottest nectar of the year, strongest at dusk."),
    ("mahonia", "Mahonia", "Mahonia aquifolium", "11-20", "01-02", "pale yellow", 3, 3,
     "Winter-flowering Oregon grape; its window wraps the new year."),
    ("rape", "Oilseed rape", "Brassica napus", "04-15", "06-15", "pale yellow", 5, 3,
     "Short, violent flow from the field next door; watch for early swarms."),
    ("phacelia", "Phacelia", "Phacelia tanacetifolia", "06-05", "08-20", "blue", 5, 5,
     "The best green-manure bee plant: six weeks of nectar and blue pollen."),
    ("poppy", "Poppy", "Papaver rhoeas", "06-01", "08-15", "grey-black", 0, 3,
     "Common poppy is a pollen stop only: dark loads and almost no nectar."),
    ("raspberry", "Raspberry", "Rubus idaeus", "05-15", "07-05", "pale grey", 5, 4,
     "Cane fruit gives a rich, white-wax flow and surplus honey if the weather holds."),
    ("rosemary", "Rosemary", "Salvia rosmarinus", "03-01", "05-10", "pale blue", 3, 2,
     "The first garden shrub to open in spring; a mild winter keeps it flowering."),
    ("rowan", "Rowan", "Sorbus aucuparia", "05-05", "06-05", "cream", 3, 3,
     "Mountain ash blossom feeds the post-swarm build-up in a cold May."),
    ("snowdrop", "Snowdrop", "Galanthus nivalis", "01-15", "03-10", "pale grey", 2, 3,
     "First forage after the winter cluster; watch for bees at midday."),
    ("sycamore", "Sycamore", "Acer pseudoplatanus", "04-05", "05-15", "pale green", 3, 3,
     "A huge, underrated spring tree; its aphids add a honeydew flow in June."),
    ("willow", "Willow", "Salix caprea", "03-01", "05-15", "lemon yellow", 4, 4,
     "Goat willow: pollen and nectar for the first real brood expansion."),
    ("white-clover", "White clover", "Trifolium repens", "05-20", "09-10", "cream-brown", 5, 4,
     "The backbone of the summer flow wherever the lawn is not mown flat."),
    ("mustard", "White mustard", "Sinapis alba", "06-01", "08-31", "pale yellow", 4, 4,
     "Fast cover crop; bees find it within a week of the first open flower."),
)


def parse_month_day(value: str) -> tuple[int, int]:
    """Turn "MM-DD" into a (month, day) pair, rejecting impossible values."""
    try:
        month_text, day_text = value.split("-")
        month, day = int(month_text), int(day_text)
    except ValueError:
        raise ValueError(f"bad month-day {value!r}, expected MM-DD") from None
    if not 1 <= month <= 12:
        raise ValueError(f"month out of range in {value!r}")
    if not 1 <= day <= 31:
        raise ValueError(f"day out of range in {value!r}")
    return month, day


@dataclass(frozen=True)
class BloomSource:
    """One nectar or pollen plant from the bundled reference set."""

    id: str
    common_name: str
    latin_name: str
    bloom_start: str
    bloom_end: str
    pollen_color: str
    nectar_value: int
    pollen_value: int
    note: str

    @property
    def start(self) -> tuple[int, int]:
        return parse_month_day(self.bloom_start)

    @property
    def end(self) -> tuple[int, int]:
        return parse_month_day(self.bloom_end)

    @property
    def wraps_year(self) -> bool:
        return self.start > self.end


def _build_sources() -> tuple[BloomSource, ...]:
    """Materialise RAW_SOURCES, failing loudly once if the dataset is broken."""
    problems: list[str] = []
    sources: list[BloomSource] = []
    seen: set[str] = set()
    for row in RAW_SOURCES:
        source = BloomSource(*row)
        if source.id in seen:
            problems.append(f"{source.id}: duplicate id")
        seen.add(source.id)
        for label, raw in (("bloom_start", source.bloom_start), ("bloom_end", source.bloom_end)):
            try:
                parse_month_day(raw)
            except ValueError as exc:
                problems.append(f"{source.id}: {label} {exc}")
        for label, value in (("nectar_value", source.nectar_value),
                             ("pollen_value", source.pollen_value)):
            if not 0 <= value <= 5:
                problems.append(f"{source.id}: {label} {value} is outside 0-5")
        if not source.common_name.strip() or not source.latin_name.strip():
            problems.append(f"{source.id}: missing common or Latin name")
        sources.append(source)
    if problems:
        print("bloomindex: the bundled bloom dataset is invalid:", file=sys.stderr)
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        raise SystemExit(EXIT_USAGE)
    return tuple(sources)


SOURCES: tuple[BloomSource, ...] = _build_sources()
BY_NAME: tuple[BloomSource, ...] = tuple(
    sorted(SOURCES, key=lambda source: (source.common_name.lower(), source.id))
)
SUGGESTED_QUERIES: tuple[str, ...] = ("lavender", "trifolium", "apis")


# ---------------------------------------------------------------------------
# Bloom-window maths
# ---------------------------------------------------------------------------

def in_bloom(source: BloomSource, day: date) -> bool:
    """True when `day` falls inside the source window, wrap-around included."""
    start, end = source.start, source.end
    point = (day.month, day.day)
    if start <= end:
        return start <= point <= end
    return point >= start or point <= end


def format_window(source: BloomSource) -> str:
    start, end = source.start, source.end
    return f"{MONTH_ABBR[start[0] - 1]} {start[1]:02d}-{MONTH_ABBR[end[0] - 1]} {end[1]:02d}"


def window_days(source: BloomSource) -> int:
    anchor = date(WINDOW_YEAR, 1, 1)
    return sum(1 for offset in range(366) if in_bloom(source, anchor + timedelta(days=offset)))


def window_description(source: BloomSource) -> str:
    suffix = ", wraps the new year" if source.wraps_year else ""
    return f"{format_window(source)}  ({window_days(source)} days{suffix})"


def months_in_bloom(source: BloomSource) -> tuple[int, ...]:
    anchor = date(WINDOW_YEAR, 1, 1)
    months = {
        (anchor + timedelta(days=offset)).month
        for offset in range(366)
        if in_bloom(source, anchor + timedelta(days=offset))
    }
    return tuple(sorted(months))


def sources_for_month(month: int) -> list[BloomSource]:
    matching = [source for source in SOURCES if month in months_in_bloom(source)]
    return sorted(matching, key=lambda source: (source.start, source.common_name.lower()))


def nearest_populated_month(month: int) -> int | None:
    for offset in range(1, 12):
        for candidate in (month - offset, month + offset):
            if 1 <= candidate <= 12 and sources_for_month(candidate):
                return candidate
    return None


def sources_in_bloom(day: date) -> list[BloomSource]:
    """Every source whose window contains `day`, richest nectar first."""
    active = [source for source in SOURCES if in_bloom(source, day)]
    return sorted(
        active,
        key=lambda source: (-source.nectar_value, -source.pollen_value,
                            source.common_name.lower()),
    )


def search_sources(query: str | None) -> list[BloomSource]:
    """Partial match on common name, Latin name or id; alphabetical results."""
    if not query or not query.strip():
        return list(BY_NAME)
    needle = query.strip().lower()
    return [
        source
        for source in BY_NAME
        if needle in source.common_name.lower()
        or needle in source.latin_name.lower()
        or needle == source.id
    ]


# ---------------------------------------------------------------------------
# Presentation: one grid, ASCII rules, everything inside 80 columns.
# ---------------------------------------------------------------------------

def rule(char: str = RULE_HEAVY) -> str:
    return char * OUTPUT_WIDTH


def columns(cells: Sequence[str], widths: Sequence[int]) -> str:
    return " ".join(f"{cell:<{width}}" for cell, width in zip(cells, widths)).rstrip()


SOURCE_COLUMNS = (COL_NAME, COL_LATIN, COL_WINDOW, COL_VALUE, COL_VALUE, COL_COLOR)
SOURCE_HEADER = ("NAME", "LATIN NAME", "WINDOW", "N", "P", "POLLEN COLOR")


def source_header(indent: str = "  ") -> str:
    return indent + columns(SOURCE_HEADER, SOURCE_COLUMNS)


def source_row(source: BloomSource, indent: str = "  ") -> str:
    return indent + columns(
        (
            source.common_name,
            source.latin_name,
            format_window(source),
            str(source.nectar_value),
            str(source.pollen_value),
            source.pollen_color,
        ),
        SOURCE_COLUMNS,
    )


def labelled(label: str, value: str, label_width: int = 14) -> list[str]:
    """A hanging-indent label/value pair that wraps inside the 80 columns."""
    prefix = f"  {label:<{label_width}}"
    parts = textwrap.wrap(value, width=OUTPUT_WIDTH - len(prefix)) or [""]
    lines = [prefix + parts[0]]
    lines.extend(" " * len(prefix) + part for part in parts[1:])
    return lines


def indented(text: str, indent: str = "  ", width: int = OUTPUT_WIDTH) -> list[str]:
    parts = textwrap.wrap(
        " ".join(text.split()),
        width=width - len(indent),
        break_long_words=False,
        break_on_hyphens=False,
    )
    return [indent + part for part in parts] or [indent]


def excerpt(text: str, width: int = OUTPUT_WIDTH - 4) -> str:
    return textwrap.shorten(" ".join(text.split()), width=width, placeholder="...")


def count_label(sources: Sequence[object] | int) -> str:
    total = sources if isinstance(sources, int) else len(sources)
    return f"{total} source" if total == 1 else f"{total} sources"


def notes_label(count: int) -> str:
    return f"{count} note" if count == 1 else f"{count} notes"


def source_payload(source: BloomSource) -> dict[str, object]:
    return {
        "id": source.id,
        "common_name": source.common_name,
        "latin_name": source.latin_name,
        "bloom_start": source.bloom_start,
        "bloom_end": source.bloom_end,
        "window": format_window(source),
        "wraps_year": source.wraps_year,
        "pollen_color": source.pollen_color,
        "nectar_value": source.nectar_value,
        "pollen_value": source.pollen_value,
        "note": source.note,
    }


def source_detail(source: BloomSource) -> list[str]:
    """The full record for one plant: every field the reference set holds."""
    lines = [f"{source.common_name} - {source.latin_name}", rule(RULE_LIGHT)]
    lines.extend(labelled("Bloom window", window_description(source)))
    lines.extend(labelled("Pollen color", source.pollen_color))
    lines.extend(labelled("Nectar", f"{source.nectar_value} / 5"))
    lines.extend(labelled("Pollen", f"{source.pollen_value} / 5"))
    lines.extend(labelled("Field note", source.note))
    return lines


def render_source_search(query: str | None) -> list[str]:
    if not query or not query.strip():
        lines = [
            f"BloomIndex reference set - {count_label(SOURCES)} - temperate Northern Hemisphere",
            rule(),
            source_header(""),
        ]
        lines.extend(source_row(source, "") for source in BY_NAME)
        lines.append(rule(RULE_LIGHT))
        lines.append("N = nectar 1-5 (0 = pollen only) - P = pollen 1-5")
        lines.append("One plant in detail: bloomindex source lavender")
        return lines
    matches = search_sources(query)
    if not matches:
        lines = [
            f'no source matches "{query}"',
            "",
            "Try a shorter common or Latin fragment, for example:",
        ]
        lines.extend(f"  bloomindex source {example}" for example in SUGGESTED_QUERIES)
        return lines
    lines = [f'{count_label(matches)} match "{query}"', rule()]
    for position, source in enumerate(matches):
        if position:
            lines.append("")
        lines.extend(source_detail(source))
    return lines


def render_calendar(month: int | None) -> list[str]:
    if month is not None and not 1 <= month <= 12:
        raise CliError(f"--month must be between 1 and 12 (got {month})")
    if month is None:
        lines = [
            "BloomIndex bloom calendar - temperate Northern Hemisphere",
            rule(),
        ]
        for index in range(1, 13):
            active = sources_for_month(index)
            lines.append("")
            lines.append(f"{MONTH_NAMES[index - 1].upper()}  ({count_label(active)})")
            if not active:
                neighbour = nearest_populated_month(index)
                hint = f" - try --month {neighbour}" if neighbour else ""
                lines.append(f"  nothing in bloom this month{hint}")
                continue
            lines.append(source_header())
            lines.extend(source_row(source) for source in active)
        lines.append("")
        lines.append(rule(RULE_LIGHT))
        lines.append("One month in detail: bloomindex calendar --month 6")
        return lines
    active = sources_for_month(month)
    lines = [f"{MONTH_NAMES[month - 1]} - {count_label(active)} in bloom", rule()]
    if not active:
        neighbour = nearest_populated_month(month)
        hint = f" - try --month {neighbour}" if neighbour else ""
        lines.append(f"nothing in bloom this month{hint}")
        return lines
    for position, source in enumerate(active):
        if position:
            lines.append("")
        lines.append(f"{source.common_name} - {source.latin_name}")
        lines.append(rule(RULE_LIGHT))
        lines.extend(labelled("Bloom window", window_description(source)))
        lines.extend(labelled("Pollen color", source.pollen_color))
        lines.extend(labelled("Nectar", f"{source.nectar_value} / 5"))
        lines.extend(labelled("Pollen", f"{source.pollen_value} / 5"))
        lines.extend(labelled("Field note", source.note))
    lines.append("")
    lines.append(rule(RULE_LIGHT))
    lines.append(f"{count_label(active)} overlapping {MONTH_NAMES[month - 1]} in the bundled set")
    return lines


def split_bloom(day: date) -> tuple[list[BloomSource], list[BloomSource]]:
    active = sources_in_bloom(day)
    nectar = [source for source in active if source.nectar_value > 0]
    pollen_only = [source for source in active if source.nectar_value == 0]
    return nectar, pollen_only


def render_bloom(day: date) -> list[str]:
    nectar, pollen_only = split_bloom(day)
    total = len(nectar) + len(pollen_only)
    lines = [f"Bloom on {day.isoformat()} ({day.strftime('%A')})", rule()]
    if total == 0:
        lines.append(f"No sources in bloom on {day.isoformat()}.")
        lines.append("Nothing in the bundled temperate set opens on this day.")
        lines.append("Try another date: bloomindex bloom --date 2024-06-15")
        lines.append("Or read the whole year: bloomindex calendar")
        return lines
    if nectar:
        lines.append(f"Nectar sources ({len(nectar)}) - richest nectar first")
        lines.append(source_header())
        lines.extend(source_row(source) for source in nectar)
    if pollen_only:
        if nectar:
            lines.append("")
        lines.append(f"Pollen-only sources ({len(pollen_only)}) - no nectar reward")
        lines.append(source_header())
        lines.extend(source_row(source) for source in pollen_only)
    lines.append("")
    lines.append(rule(RULE_LIGHT))
    lines.append(
        f"{count_label(total)} in bloom - {len(nectar)} offering nectar - "
        f"{len(pollen_only)} pollen only"
    )
    return lines


# ---------------------------------------------------------------------------
# The local store: one JSON file, atomic replacement, guarded schema.
# ---------------------------------------------------------------------------

def resolve_data_dir(explicit: str | None) -> Path:
    raw = explicit or os.environ.get("BLOOMINDEX_HOME") or str(DEFAULT_DATA_DIR)
    return Path(raw).expanduser()


def store_file(data_dir: Path) -> Path:
    return data_dir / STORE_FILENAME


def empty_store() -> dict[str, object]:
    return {
        "schema_version": SCHEMA_VERSION,
        "next_note_id": 1,
        "hives": [],
        "notes": [],
    }


def now_stamp() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def store_problem(payload: object) -> str | None:
    """Describe what is wrong with a decoded store, or None when it is sound."""
    if not isinstance(payload, dict):
        return "the top level is not a JSON object"
    if not isinstance(payload.get("schema_version"), int):
        return "schema_version is missing or not a whole number"
    if not isinstance(payload.get("next_note_id"), int) or payload["next_note_id"] < 1:
        return "next_note_id is missing or not a positive whole number"
    for key in ("hives", "notes"):
        if not isinstance(payload.get(key), list):
            return f"the {key} entry is missing or not a list"
    hive_ids: set[str] = set()
    for hive in payload["hives"]:
        if not isinstance(hive, dict) or not isinstance(hive.get("id"), str):
            return "a hive record has no string id"
        if hive["id"] in hive_ids:
            return f"hive {hive['id']} is stored twice"
        hive_ids.add(hive["id"])
    note_ids: set[int] = set()
    for note in payload["notes"]:
        if not isinstance(note, dict):
            return "a note record is not a JSON object"
        if not isinstance(note.get("id"), int):
            return "a note record has no whole-number id"
        if note["id"] in note_ids:
            return f"note id {note['id']} is stored twice"
        note_ids.add(note["id"])
        if not isinstance(note.get("hive_id"), str) or not note["hive_id"]:
            return f"note {note['id']} has no hive id"
        if note["hive_id"] not in hive_ids:
            return f"note {note['id']} points at hive {note['hive_id']}, which is not registered"
        if not isinstance(note.get("date"), str):
            return f"note {note['id']} has no date"
        if not isinstance(note.get("body"), str):
            return f"note {note['id']} has no body"
    return None


def save_store(data_dir: Path, store: dict[str, object]) -> None:
    """Write the store with a temp file plus os.replace: never a half file."""
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise CliError(f"cannot create the data directory {data_dir}: {exc.strerror or exc}") from None
    path = store_file(data_dir)
    payload = json.dumps(store, indent=2, ensure_ascii=False) + "\n"
    temporary: str | None = None
    try:
        handle, temporary = tempfile.mkstemp(prefix=".store-", suffix=".tmp", dir=str(data_dir))
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    except OSError as exc:
        raise CliError(f"cannot write {path}: {exc.strerror or exc}") from None
    finally:
        if temporary is not None and os.path.exists(temporary):
            try:
                os.unlink(temporary)
            except OSError as exc:
                # Cleanup only - the real failure has already been reported.
                print(f"warning: could not remove temporary file {temporary}: "
                      f"{exc.strerror or exc}", file=sys.stderr)


def recover_store(data_dir: Path, path: Path, reason: str) -> dict[str, object]:
    backup = path.with_name(path.name + BACKUP_SUFFIX)
    try:
        os.replace(path, backup)
    except OSError as exc:
        raise CliError(f"cannot move the unreadable store aside ({path}): "
                       f"{exc.strerror or exc}") from None
    print(f"warning: {path} was unreadable ({reason}); moved it to {backup.name} "
          f"and started an empty store", file=sys.stderr)
    store = empty_store()
    save_store(data_dir, store)
    return store


def load_store(data_dir: Path) -> dict[str, object]:
    """Read the store, creating it when absent and healing it when corrupt."""
    path = store_file(data_dir)
    if not path.exists():
        store = empty_store()
        save_store(data_dir, store)
        return store
    try:
        raw_text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise CliError(f"cannot read {path}: {exc.strerror or exc}") from None
    except UnicodeDecodeError:
        return recover_store(data_dir, path, "it is not UTF-8 text")
    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        return recover_store(data_dir, path, f"not valid JSON, {exc.msg} at line {exc.lineno}")
    version = payload.get("schema_version") if isinstance(payload, dict) else None
    if isinstance(version, int) and version > SCHEMA_VERSION:
        raise CliError(
            f"{path} was written by a newer BloomIndex (schema {version}, this build reads "
            f"{SCHEMA_VERSION}); the file was left untouched - upgrade BloomIndex or point "
            f"--data-dir somewhere else",
            code=EXIT_SCHEMA,
        )
    problem = store_problem(payload)
    if problem is not None:
        return recover_store(data_dir, path, problem)
    return payload


def find_hive(store: dict[str, object], hive_id: str) -> dict[str, object] | None:
    for hive in store["hives"]:  # type: ignore[union-attr]
        if hive["id"] == hive_id:
            return hive
    return None


def register_hive(store: dict[str, object], hive_id: str, label: str) -> dict[str, object]:
    hive = {"id": hive_id, "label": label, "created_at": now_stamp()}
    store["hives"].append(hive)  # type: ignore[union-attr]
    return hive


def normalise_hive_id(raw: str) -> str:
    hive_id = " ".join(raw.split()).upper()
    if not hive_id:
        raise CliError("--hive needs an identifier, for example --hive H1")
    if len(hive_id) > 12:
        raise CliError(f'hive id "{hive_id}" is too long - use 12 characters or fewer, '
                       f"for example H1 or ORCHARD-2")
    return hive_id


def hive_label(store: dict[str, object], hive_id: str) -> str:
    hive = find_hive(store, hive_id)
    return str(hive["label"]) if hive else hive_id


ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def parse_cli_date(value: str, flag: str) -> date:
    text = value.strip()
    if not ISO_DATE.match(text):
        raise CliError(f'invalid date "{value}" for {flag}: use YYYY-MM-DD, for example 2024-06-15')
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise CliError(f'invalid date "{value}" for {flag}: that day does not exist') from None


def linked_sources(note: dict[str, object]) -> list[BloomSource]:
    """Derived at read time (D4): stored links would go stale with the dataset."""
    try:
        day = date.fromisoformat(str(note["date"]))
    except ValueError:
        return []
    return sources_in_bloom(day)


# ---------------------------------------------------------------------------
# Note views
# ---------------------------------------------------------------------------

NOTE_COLUMNS = (4, 11, 12, 14, 7)
NOTE_HEADER = ("ID", "DATE", "HIVE", "LABEL", "SOURCES")

HIVE_COLUMNS = (12, 16, 6, 16)
HIVE_HEADER = ("HIVE", "LABEL", "NOTES", "LAST INSPECTION")


def note_row(note: dict[str, object], store: dict[str, object]) -> str:
    links = linked_sources(note)
    return columns(
        (
            f"#{note['id']}",
            str(note["date"]),
            str(note["hive_id"]),
            hive_label(store, str(note["hive_id"]))[:14],
            str(len(links)),
        ),
        NOTE_COLUMNS,
    )


def note_block(note: dict[str, object], store: dict[str, object],
               show_links: bool) -> list[str]:
    lines = [note_row(note, store)]
    lines.extend(indented(str(note["body"]), indent="  "))
    if show_links:
        links = linked_sources(note)
        if not links:
            lines.append("  linked: nothing in bloom on this date")
        else:
            names = ", ".join(source.common_name for source in links)
            parts = textwrap.wrap(names, width=OUTPUT_WIDTH - 12) or [""]
            lines.append(f"  linked: {parts[0]}")
            lines.extend(f"          {part}" for part in parts[1:])
    return lines


def render_note_list(store: dict[str, object], notes: Sequence[dict[str, object]],
                     show_links: bool) -> list[str]:
    lines = [
        f"Inspection notes - {notes_label(len(notes))} (newest first)",
        rule(),
        columns(NOTE_HEADER, NOTE_COLUMNS),
    ]
    for position, note in enumerate(notes):
        if position:
            lines.append("")
        lines.extend(note_block(note, store, show_links))
    return lines


def render_hive_summary(store: dict[str, object], notes: Sequence[dict[str, object]]) -> list[str]:
    counts: dict[str, list[dict[str, object]]] = {}
    for note in notes:
        counts.setdefault(str(note["hive_id"]), []).append(note)
    lines = [f"Hive summary - {len(counts)} hive{'s' if len(counts) != 1 else ''}", rule(),
             columns(HIVE_HEADER, HIVE_COLUMNS)]
    for hive_id in sorted(counts):
        group = counts[hive_id]
        last = max(str(note["date"]) for note in group)
        lines.append(columns(
            (hive_id, hive_label(store, hive_id)[:16], str(len(group)), last),
            HIVE_COLUMNS,
        ))
    return lines


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def emit(lines: Iterable[str]) -> None:
    for line in lines:
        print(line)


def emit_json(payload: object) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False))


def empty_note_view(total_notes: int) -> list[str]:
    if total_notes == 0:
        return [
            "No inspection notes yet.",
            "",
            "Record the first one with:",
            '  bloomindex note add --hive H1 --label "Back garden" --body "Calm colony"',
            "",
            "The bloom sources active on the inspection date are linked automatically.",
        ]
    return [
        "No notes match those filters.",
        "",
        "Clear them and list everything: bloomindex note list",
        "Or widen the range: bloomindex note list --from 2024-01-01 --to 2024-12-31",
    ]


def cmd_source(args: argparse.Namespace) -> int:
    matches = search_sources(args.query)
    if args.json:
        emit_json({
            "query": args.query,
            "count": len(matches),
            "sources": [source_payload(source) for source in matches],
        })
        return EXIT_OK
    emit(render_source_search(args.query))
    return EXIT_OK


def cmd_calendar(args: argparse.Namespace) -> int:
    if args.json:
        if args.month is not None and not 1 <= args.month <= 12:
            raise CliError(f"--month must be between 1 and 12 (got {args.month})")
        months = [args.month] if args.month is not None else list(range(1, 13))
        emit_json({
            "region": "temperate Northern Hemisphere",
            "months": [
                {
                    "month": month,
                    "name": MONTH_NAMES[month - 1],
                    "sources": [source_payload(source) for source in sources_for_month(month)],
                }
                for month in months
            ],
        })
        return EXIT_OK
    emit(render_calendar(args.month))
    return EXIT_OK


def cmd_bloom(args: argparse.Namespace) -> int:
    day = parse_cli_date(args.date, "--date") if args.date else date.today()
    nectar, pollen_only = split_bloom(day)
    if args.json:
        emit_json({
            "date": day.isoformat(),
            "weekday": day.strftime("%A"),
            "nectar_sources": [source_payload(source) for source in nectar],
            "pollen_only_sources": [source_payload(source) for source in pollen_only],
        })
        return EXIT_OK
    emit(render_bloom(day))
    return EXIT_OK


def cmd_note_add(args: argparse.Namespace) -> int:
    body = " ".join(str(args.body).split())
    if not body:
        raise CliError('a note body is required - pass --body "what you saw in the hive"')
    hive_id = normalise_hive_id(args.hive)
    day = parse_cli_date(args.date, "--date") if args.date else date.today()
    label = " ".join(str(args.label).split()) if args.label else None

    data_dir = resolve_data_dir(args.data_dir)
    store = load_store(data_dir)
    hive = find_hive(store, hive_id)
    if hive is None:
        hive = register_hive(store, hive_id, label or hive_id)
    elif label:
        hive["label"] = label

    note = {
        "id": int(store["next_note_id"]),
        "hive_id": hive_id,
        "date": day.isoformat(),
        "body": body,
        "created_at": now_stamp(),
    }
    store["notes"].append(note)
    store["next_note_id"] = note["id"] + 1
    save_store(data_dir, store)

    linked = linked_sources(note)
    if args.json:
        emit_json({
            "store": str(store_file(data_dir)),
            "note": note,
            "hive": hive,
            "linked_sources": [source_payload(source) for source in linked],
        })
        return EXIT_OK
    hive_text = f"hive {hive_id}"
    if str(hive["label"]) != hive_id:
        hive_text += f" ({hive['label']})"
    lines = [f"Saved note #{note['id']} - {hive_text} - {day.isoformat()}", rule()]
    lines.extend(labelled("Inspection", body))
    lines.append("")
    if linked:
        lines.extend(labelled("Forage", f"{count_label(linked)} in bloom on {day.isoformat()}, "
                                        f"linked to this note"))
        lines.append(source_header())
        lines.extend(source_row(source) for source in linked)
    else:
        lines.extend(labelled("Forage", f"nothing in bloom on {day.isoformat()} - 0 sources linked"))
        lines.append("  The note is saved; read the year with: bloomindex calendar")
    lines.append("")
    lines.append(rule(RULE_LIGHT))
    lines.append(f"Store: {store_file(data_dir)}")
    emit(lines)
    return EXIT_OK


def filtered_notes(store: dict[str, object], args: argparse.Namespace) -> list[dict[str, object]]:
    notes: list[dict[str, object]] = list(store["notes"])
    start = parse_cli_date(args.from_date, "--from") if args.from_date else None
    end = parse_cli_date(args.to_date, "--to") if args.to_date else None
    if start and end and start > end:
        raise CliError(f"--from {start.isoformat()} is after --to {end.isoformat()}")
    if args.hive:
        hive_id = normalise_hive_id(args.hive)
        notes = [note for note in notes if note["hive_id"] == hive_id]
    if start:
        notes = [note for note in notes if str(note["date"]) >= start.isoformat()]
    if end:
        notes = [note for note in notes if str(note["date"]) <= end.isoformat()]
    notes.sort(key=lambda note: (str(note["date"]), int(note["id"])), reverse=True)
    return notes


def cmd_note_list(args: argparse.Namespace) -> int:
    data_dir = resolve_data_dir(args.data_dir)
    store = load_store(data_dir)
    total = len(store["notes"])
    notes = filtered_notes(store, args)
    if args.json:
        emit_json({
            "store": str(store_file(data_dir)),
            "count": len(notes),
            "notes": [
                {
                    **note,
                    "hive_label": hive_label(store, str(note["hive_id"])),
                    "linked_sources": [source_payload(source) for source in linked_sources(note)],
                }
                for note in notes
            ],
        })
        return EXIT_OK
    if not notes:
        emit(empty_note_view(total))
        return EXIT_OK
    lines = render_hive_summary(store, notes) if args.by_hive else render_note_list(store, notes,
                                                                                  args.show_links)
    hives = len({str(note["hive_id"]) for note in notes})
    lines.append("")
    lines.append(rule(RULE_LIGHT))
    lines.append(f"{notes_label(len(notes))} across {hives} hive{'s' if hives != 1 else ''} - "
                 f"store: {store_file(data_dir)}")
    emit(lines)
    return EXIT_OK


def cmd_note_delete(args: argparse.Namespace) -> int:
    raw = str(args.note_id).strip()
    if not raw.isdigit():
        raise CliError(f'"{raw}" is not a note id - ids are whole numbers, see bloomindex note list')
    note_id = int(raw)
    data_dir = resolve_data_dir(args.data_dir)
    store = load_store(data_dir)
    notes = store["notes"]
    for index, note in enumerate(notes):
        if note["id"] == note_id:
            removed = notes.pop(index)
            break
    else:
        raise CliError(f"no note has id {note_id} - run 'bloomindex note list' to see the ids you have")
    save_store(data_dir, store)
    if args.json:
        emit_json({"deleted": removed, "remaining": len(notes)})
        return EXIT_OK
    print(f"Deleted note #{note_id} ({removed['date']}, hive {removed['hive_id']}) - "
          f"{notes_label(len(notes))} left")
    return EXIT_OK


def cmd_note_usage(args: argparse.Namespace) -> int:
    raise CliError("note needs a command - use 'bloomindex note add', 'bloomindex note list' "
                   "or 'bloomindex note delete'")


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

class BloomIndexParser(argparse.ArgumentParser):
    """Argparse with one-line, non-scrolling errors (scriptable, single line)."""

    def error(self, message: str) -> None:
        raise CliError(f"{message} - run 'bloomindex --help' for usage")


def data_dir_help() -> str:
    resolved = os.environ.get("BLOOMINDEX_HOME") or str(DEFAULT_DATA_DIR)
    return (f"directory holding {STORE_FILENAME} "
            f"(default: $BLOOMINDEX_HOME or {resolved})")


def add_global_flags(parser: argparse.ArgumentParser, *, suppress_defaults: bool = False) -> None:
    """Every subcommand accepts the global flags, before or after it."""
    parser.add_argument("--data-dir", metavar="PATH",
                        default=argparse.SUPPRESS if suppress_defaults else None,
                        help=data_dir_help())
    parser.add_argument("--json", action="store_true",
                        default=argparse.SUPPRESS if suppress_defaults else False,
                        help="print machine-readable JSON on stdout instead of text")


EPILOG = """\
examples:
  bloomindex calendar
  bloomindex calendar --month 6
  bloomindex bloom --date 2024-06-15
  bloomindex source lavender
  bloomindex note add --hive H1 --label "Back garden" --body "Calm colony"
  bloomindex note list --by-hive
  bloomindex note delete 3
"""


def build_parser() -> argparse.ArgumentParser:
    parser = BloomIndexParser(
        prog="bloomindex",
        description="Pollen and nectar calendar for beekeepers - temperate Northern Hemisphere, "
                    "offline, single user.",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    add_global_flags(parser)
    parser.add_argument("--version", action="version", version=f"bloomindex {__version__}")

    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")

    source_parser = subparsers.add_parser(
        "source",
        help="look up bloom sources by common or Latin name, or list the whole set",
        description="Search the bundled temperate bloom set by common name, Latin name or id. "
                    "With no query, every source is listed alphabetically.",
    )
    add_global_flags(source_parser, suppress_defaults=True)
    source_parser.add_argument("query", nargs="?", metavar="QUERY",
                               help="partial common or Latin name (lavender, trifolium, apis)")
    source_parser.set_defaults(handler=cmd_source)

    calendar_parser = subparsers.add_parser(
        "calendar",
        help="print the twelve-month bloom timeline, optionally one month in detail",
        description="Print the forage year month by month: every source whose window overlaps "
                    "the month, with its start and end dates.",
    )
    add_global_flags(calendar_parser, suppress_defaults=True)
    calendar_parser.add_argument("--month", type=int, metavar="N",
                                 help="print one month in detail (1 = January ... 12 = December)")
    calendar_parser.set_defaults(handler=cmd_calendar)

    bloom_parser = subparsers.add_parser(
        "bloom",
        help="list what is in bloom on one date (default: today)",
        description="Answer 'what nectar and pollen is available today': nectar sources sorted "
                    "by value, then pollen-only sources.",
    )
    add_global_flags(bloom_parser, suppress_defaults=True)
    bloom_parser.add_argument("--date", metavar="YYYY-MM-DD",
                              help="date to inspect (ISO, default: today)")
    bloom_parser.set_defaults(handler=cmd_bloom)

    note_parser = subparsers.add_parser(
        "note",
        help="record, review and delete hive inspection notes",
        description="Inspection notes live in one JSON file. Each note is linked to the bloom "
                    "sources active on its inspection date.",
    )
    add_global_flags(note_parser, suppress_defaults=True)
    note_parser.set_defaults(handler=cmd_note_usage)
    note_sub = note_parser.add_subparsers(dest="note_command", metavar="{add,list,delete}")

    add_parser = note_sub.add_parser(
        "add",
        help="save an inspection note and link it to that day's bloom",
        description="Save a note against a hive and a date. An unseen hive id is registered "
                    "automatically so later notes reuse it.",
    )
    add_global_flags(add_parser, suppress_defaults=True)
    add_parser.add_argument("--hive", required=True, metavar="ID",
                            help="hive identifier, e.g. H1 (registered on first use)")
    add_parser.add_argument("--label", metavar="TEXT",
                            help='human label for a new hive, e.g. "Back garden"')
    add_parser.add_argument("--date", metavar="YYYY-MM-DD",
                            help="inspection date (ISO, default: today)")
    add_parser.add_argument("--body", required=True, metavar="TEXT",
                            help="what you saw in the hive")
    add_parser.set_defaults(handler=cmd_note_add)

    list_parser = note_sub.add_parser(
        "list",
        help="list, filter or summarise inspection notes",
        description="List notes newest first, filter them by hive and date range, summarise them "
                    "per hive, or expand their linked bloom sources.",
    )
    add_global_flags(list_parser, suppress_defaults=True)
    list_parser.add_argument("--hive", metavar="ID", help="only notes for this hive")
    list_parser.add_argument("--from", dest="from_date", metavar="YYYY-MM-DD",
                             help="earliest inspection date to show")
    list_parser.add_argument("--to", dest="to_date", metavar="YYYY-MM-DD",
                             help="latest inspection date to show")
    list_parser.add_argument("--by-hive", action="store_true",
                             help="summarise each hive with its note count and last inspection")
    list_parser.add_argument("--show-links", action="store_true",
                             help="expand the bloom sources linked to each note")
    list_parser.set_defaults(handler=cmd_note_list)

    delete_parser = note_sub.add_parser(
        "delete",
        help="delete one note by id and rewrite the store",
        description="Remove a note by id. The store is rewritten atomically; the remaining notes "
                    "are untouched.",
    )
    add_global_flags(delete_parser, suppress_defaults=True)
    delete_parser.add_argument("note_id", metavar="ID",
                               help="id of the note to delete (see bloomindex note list)")
    delete_parser.set_defaults(handler=cmd_note_delete)

    return parser


def report_error(exc: CliError) -> int:
    print(f"error: {exc.message}", file=sys.stderr)
    return exc.code


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(list(argv) if argv is not None else None)
    except CliError as exc:
        return report_error(exc)
    except SystemExit as exc:  # --help and --version exit through argparse
        code = exc.code
        return code if isinstance(code, int) else EXIT_OK
    handler = getattr(args, "handler", None)
    try:
        if handler is None:
            parser.print_help()
            return EXIT_OK
        return int(handler(args))
    except CliError as exc:
        return report_error(exc)
    except BrokenPipeError:
        # A closed pipe (`| head`) is not an error: stop writing and exit quietly.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
