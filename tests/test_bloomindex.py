"""Tests for BloomIndex: reference data, calendars, date queries, note store.

Every test drives the real command line through ``bloomindex.main(argv)`` so the
exit codes, stdout/stderr split and store writes are the ones a user gets.
"""

from __future__ import annotations

import json
import re
import shlex
from datetime import date
from pathlib import Path

import pytest

import bloomindex


@pytest.fixture()
def data_dir(tmp_path, monkeypatch):
    """A throw-away store directory; nothing ever touches the real home dir."""
    monkeypatch.chdir(tmp_path)
    home = tmp_path / "data"
    monkeypatch.setenv("BLOOMINDEX_HOME", str(home))
    return home


def run(capsys, *argv):
    code = bloomindex.main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def add_note(capsys, data, hive, day, body, label=None):
    argv = ["note", "add", "--data-dir", str(data), "--hive", hive,
            "--date", day, "--body", body]
    if label:
        argv.extend(["--label", label])
    return run(capsys, *argv)


def read_store(data):
    return json.loads((data / "store.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# T1 - command line skeleton, help and exit codes
# ---------------------------------------------------------------------------

def test_help_lists_every_command_and_the_data_dir_default(capsys, data_dir, monkeypatch):
    monkeypatch.delenv("BLOOMINDEX_HOME", raising=False)
    code, out, err = run(capsys, "--help")
    assert code == 0
    assert err == ""
    for command in ("source", "calendar", "bloom", "note"):
        assert command in out
    assert "store.json" in out
    assert str(bloomindex.DEFAULT_DATA_DIR) in out


def test_help_documents_the_data_dir_override(capsys, data_dir):
    code, out, _ = run(capsys, "--help")
    assert code == 0
    assert "$BLOOMINDEX_HOME" in out


def test_unknown_command_prints_one_line_and_exits_two(capsys, data_dir):
    code, out, err = run(capsys, "xyz")
    assert code == 2
    assert out == ""
    assert len(err.strip().splitlines()) == 1
    assert "xyz" in err


def test_version_flag(capsys, data_dir):
    code, out, _ = run(capsys, "--version")
    assert code == 0
    assert bloomindex.__version__ in out


def test_bare_invocation_prints_usage_and_exits_zero(capsys, data_dir):
    code, out, _ = run(capsys)
    assert code == 0
    assert "usage: bloomindex" in out


def test_bare_note_command_explains_the_subcommands(capsys, data_dir):
    code, _, err = run(capsys, "note")
    assert code == 2
    assert "note add" in err


def test_data_dir_resolves_from_environment(capsys, data_dir):
    code, out, _ = run(capsys, "note", "list")
    assert code == 0
    assert "No inspection notes yet." in out
    assert (data_dir / "store.json").exists()


# ---------------------------------------------------------------------------
# T2 - bundled dataset and source lookup
# ---------------------------------------------------------------------------

def test_dataset_is_complete_and_well_formed():
    assert len(bloomindex.SOURCES) >= 24
    assert len({source.id for source in bloomindex.SOURCES}) == len(bloomindex.SOURCES)
    for source in bloomindex.SOURCES:
        assert source.common_name and source.latin_name and source.pollen_color
        assert 0 <= source.nectar_value <= 5
        assert 0 <= source.pollen_value <= 5
        assert bloomindex.months_in_bloom(source), source.id
    assert any(source.wraps_year for source in bloomindex.SOURCES)
    assert any(source.nectar_value == 0 for source in bloomindex.SOURCES)


def test_source_lookup_by_common_name(capsys, data_dir):
    code, out, _ = run(capsys, "source", "lavender")
    assert code == 0
    assert "Lavandula angustifolia" in out
    assert "Jun 10-Aug 10" in out
    assert "violet-grey" in out
    assert "5 / 5" in out


def test_source_lookup_by_latin_fragment(capsys, data_dir):
    code, out, _ = run(capsys, "source", "apis")
    assert code == 0
    assert "Sinapis alba" in out
    assert "White mustard" in out


def test_source_without_query_lists_everything_alphabetically(capsys, data_dir):
    code, out, _ = run(capsys, "source")
    assert code == 0
    assert str(len(bloomindex.SOURCES)) in out
    positions = [out.index(source.common_name) for source in bloomindex.SOURCES]
    expected = [out.index(source.common_name) for source in bloomindex.BY_NAME]
    assert positions != [] and expected == sorted(expected)


def test_source_without_query_shows_windows_values_and_colours(capsys, data_dir):
    _, out, _ = run(capsys, "source")
    assert "WINDOW" in out and "POLLEN COLOR" in out
    assert "Oct 10" in out or "Dec" in out


def test_unmatched_source_query_suggests_examples(capsys, data_dir):
    code, out, _ = run(capsys, "source", "triffid")
    assert code == 0
    assert 'no source matches "triffid"' in out
    assert out.count("bloomindex source ") >= 3


# ---------------------------------------------------------------------------
# T3 - twelve-month calendar
# ---------------------------------------------------------------------------

def test_calendar_prints_twelve_month_blocks(capsys, data_dir):
    code, out, _ = run(capsys, "calendar")
    assert code == 0
    for index, name in enumerate(bloomindex.MONTH_NAMES, start=1):
        assert f"{name.upper()}  (" in out
    assert "Jan 15-Mar 10" in out


def test_calendar_lists_a_wrapping_window_in_december_and_january(capsys, data_dir):
    code, december, _ = run(capsys, "calendar", "--month", "12")
    assert code == 0
    code, january, _ = run(capsys, "calendar", "--month", "1")
    assert code == 0
    assert "Mahonia" in december and "Mahonia" in january
    assert "wraps the new year" in december
    assert "wraps the new year" in january


def test_calendar_month_detail_is_a_single_month(capsys, data_dir):
    code, out, _ = run(capsys, "calendar", "--month", "6")
    assert code == 0
    assert out.startswith("June")
    assert "JULY  (" not in out
    assert "Pollen color" in out
    assert out.count("Bloom window") == len(bloomindex.sources_for_month(6))


def test_calendar_rejects_an_out_of_range_month(capsys, data_dir):
    code, out, err = run(capsys, "calendar", "--month", "13")
    assert code == 2
    assert out == ""
    assert len(err.strip().splitlines()) == 1
    assert "1 and 12" in err


def test_calendar_is_deterministic(capsys, data_dir):
    _, first, _ = run(capsys, "calendar")
    _, second, _ = run(capsys, "calendar")
    assert first == second


# ---------------------------------------------------------------------------
# T4 - bloom on a date
# ---------------------------------------------------------------------------

def test_bloom_splits_nectar_from_pollen_only_sorted_by_value(capsys, data_dir):
    code, out, _ = run(capsys, "bloom", "--date", "2024-06-15")
    assert code == 0
    nectar_part, pollen_part = out.split("Pollen-only sources")
    assert "Nectar sources" in nectar_part
    expected = [source.common_name for source in bloomindex.sources_in_bloom(date(2024, 6, 15))
                if source.nectar_value > 0]
    found = [name for name in expected if name in nectar_part]
    assert found == expected
    assert "Poppy" in pollen_part
    values = [source.nectar_value for source in bloomindex.sources_in_bloom(date(2024, 6, 15))
              if source.nectar_value > 0]
    assert values == sorted(values, reverse=True)


def test_bloom_defaults_to_today(capsys, data_dir):
    code, out, _ = run(capsys, "bloom")
    assert code == 0
    assert date.today().isoformat() in out


def test_bloom_on_an_empty_day_names_the_date_and_exits_zero(capsys, data_dir):
    code, out, _ = run(capsys, "bloom", "--date", "2024-01-05")
    assert code == 0
    assert "No sources in bloom on 2024-01-05" in out
    assert "bloomindex calendar" in out


def test_bloom_rejects_an_impossible_date(capsys, data_dir):
    code, out, err = run(capsys, "bloom", "--date", "2024-02-30")
    assert code == 2
    assert out == ""
    assert len(err.strip().splitlines()) == 1
    assert "2024-02-30" in err


def test_bloom_rejects_a_non_iso_date(capsys, data_dir):
    code, _, err = run(capsys, "bloom", "--date", "15/06/2024")
    assert code == 2
    assert "YYYY-MM-DD" in err


# ---------------------------------------------------------------------------
# T5 - store creation, atomic writes, corruption and schema guarding
# ---------------------------------------------------------------------------

def test_first_note_command_creates_an_empty_versioned_store(capsys, data_dir):
    code, out, _ = run(capsys, "note", "list")
    assert code == 0
    store = read_store(data_dir)
    assert store["schema_version"] == bloomindex.SCHEMA_VERSION
    assert store["notes"] == []
    assert "No inspection notes yet." in out


def test_saving_a_note_leaves_no_temporary_files(capsys, data_dir):
    add_note(capsys, data_dir, "H1", "2024-06-15", "Calm colony, laying queen.")
    leftovers = [path.name for path in data_dir.iterdir() if path.name.startswith(".store-")]
    assert leftovers == []
    assert read_store(data_dir)["notes"][0]["body"] == "Calm colony, laying queen."


def test_corrupt_store_is_backed_up_and_replaced(capsys, data_dir):
    data_dir.mkdir(parents=True)
    (data_dir / "store.json").write_text("{ this is not json", encoding="utf-8")
    code, out, err = run(capsys, "note", "list")
    assert code == 0
    assert "No inspection notes yet." in out
    assert "store.json.bak" in err
    assert (data_dir / "store.json.bak").read_text(encoding="utf-8") == "{ this is not json"
    assert read_store(data_dir)["notes"] == []


def test_store_with_newer_schema_is_refused_and_untouched(capsys, data_dir):
    data_dir.mkdir(parents=True)
    original = json.dumps({"schema_version": 99, "next_note_id": 1, "hives": [], "notes": []})
    (data_dir / "store.json").write_text(original, encoding="utf-8")
    code, out, err = run(capsys, "note", "list")
    assert code == 3
    assert out == ""
    assert len(err.strip().splitlines()) == 1
    assert (data_dir / "store.json").read_text(encoding="utf-8") == original


# ---------------------------------------------------------------------------
# T6 - note capture with automatic bloom linking
# ---------------------------------------------------------------------------

def test_note_add_saves_and_echoes_linked_bloom(capsys, data_dir):
    code, out, _ = run(capsys, "note", "add", "--hive", "H1", "--label", "Back garden",
                       "--date", "2024-06-15", "--body", "calm, laying queen")
    assert code == 0
    assert "Saved note #1" in out
    assert "calm, laying queen" in out
    assert "Phacelia" in out
    store = read_store(data_dir)
    assert store["notes"][0]["hive_id"] == "H1"
    assert store["notes"][0]["date"] == "2024-06-15"
    assert store["hives"][0]["label"] == "Back garden"


def test_note_add_registers_an_unseen_hive(capsys, data_dir):
    code, out, _ = run(capsys, "note", "add", "--hive", "orchard-2", "--label", "Orchard row",
                       "--date", "2024-05-20", "--body", "Cast swarm hived.")
    assert code == 0
    store = read_store(data_dir)
    assert [hive["id"] for hive in store["hives"]] == ["ORCHARD-2"]
    _, summary, _ = run(capsys, "note", "list", "--by-hive")
    assert "ORCHARD-2" in summary
    assert "Orchard row" in summary


def test_note_add_rejects_an_empty_body_without_writing(capsys, data_dir):
    code, out, err = run(capsys, "note", "add", "--hive", "H1", "--body", "   ")
    assert code == 2
    assert out == ""
    assert "note body is required" in err
    assert not (data_dir / "store.json").exists()


def test_note_add_rejects_a_bad_date_without_writing(capsys, data_dir):
    code, _, err = run(capsys, "note", "add", "--hive", "H1", "--date", "2024-13-01",
                       "--body", "Queen seen.")
    assert code == 2
    assert "invalid date" in err
    assert not (data_dir / "store.json").exists()


def test_note_on_an_empty_bloom_day_still_saves(capsys, data_dir):
    code, out, _ = run(capsys, "note", "add", "--hive", "H1", "--date", "2024-01-05",
                       "--body", "Winter check: cluster tight.")
    assert code == 0
    assert "0 sources linked" in out
    assert len(read_store(data_dir)["notes"]) == 1


# ---------------------------------------------------------------------------
# T7 - listing, filtering, summary, link expansion, delete
# ---------------------------------------------------------------------------

@pytest.fixture()
def three_notes(capsys, data_dir):
    add_note(capsys, data_dir, "H1", "2024-06-15", "Calm colony, laying queen.", "Back garden")
    add_note(capsys, data_dir, "H2", "2024-05-20", "Cast swarm hived.", "Orchard")
    add_note(capsys, data_dir, "H1", "2024-06-02", "Added a super.", "Back garden")
    return data_dir


def test_note_list_is_newest_first_with_links_count(capsys, three_notes):
    code, out, _ = run(capsys, "note", "list")
    assert code == 0
    listed = re.findall(r"^#(\d+)", out, flags=re.MULTILINE)
    assert listed == ["1", "3", "2"]
    dates = [note["date"] for note in read_store(three_notes)["notes"]]
    assert sorted(dates, reverse=True) == ["2024-06-15", "2024-06-02", "2024-05-20"]
    assert "2024-06-15" in out and "Back garden" in out
    assert "3 notes across 2 hives" in out


def test_note_list_filters_by_hive_and_date(capsys, three_notes):
    code, out, _ = run(capsys, "note", "list", "--hive", "h1",
                       "--from", "2024-06-01", "--to", "2024-06-30")
    assert code == 0
    assert "#3" in out and "#1" in out
    assert "#2" not in out
    code, out, _ = run(capsys, "note", "list", "--from", "2024-06-16")
    assert code == 0
    assert "#1" not in out


def test_note_list_rejects_a_reversed_range(capsys, three_notes):
    code, _, err = run(capsys, "note", "list", "--from", "2024-07-01", "--to", "2024-06-01")
    assert code == 2
    assert "after" in err


def test_note_list_by_hive_summarises_counts_and_last_date(capsys, three_notes):
    code, out, _ = run(capsys, "note", "list", "--by-hive")
    assert code == 0
    assert "Hive summary" in out
    h1 = next(line for line in out.splitlines() if line.startswith("H1"))
    h2 = next(line for line in out.splitlines() if line.startswith("H2"))
    assert h1.split()[-2:] == ["2", "2024-06-15"]
    assert h2.split()[-2:] == ["1", "2024-05-20"]


def test_show_links_expands_source_names(capsys, three_notes):
    code, out, _ = run(capsys, "note", "list", "--show-links")
    assert code == 0
    assert "linked: " in out
    assert "Phacelia" in out


def test_note_list_reports_an_empty_filtered_view(capsys, three_notes):
    code, out, _ = run(capsys, "note", "list", "--hive", "H9")
    assert code == 0
    assert "No notes match those filters." in out
    assert "bloomindex note list" in out


def test_note_delete_removes_and_rewrites_the_store(capsys, three_notes):
    code, out, _ = run(capsys, "note", "delete", "3")
    assert code == 0
    assert "Deleted note #3" in out
    assert [note["id"] for note in read_store(three_notes)["notes"]] == [1, 2]
    _, listing, _ = run(capsys, "note", "list")
    assert "#3" not in listing


def test_note_delete_unknown_id_exits_two_and_keeps_the_store(capsys, three_notes):
    before = read_store(three_notes)
    code, _, err = run(capsys, "note", "delete", "99")
    assert code == 2
    assert "no note has id 99" in err
    assert read_store(three_notes) == before


def test_note_delete_rejects_a_non_numeric_id(capsys, three_notes):
    code, _, err = run(capsys, "note", "delete", "abc")
    assert code == 2
    assert "not a note id" in err


# ---------------------------------------------------------------------------
# Presentation and machine-readable output
# ---------------------------------------------------------------------------

def test_every_text_view_fits_eighty_columns(capsys, three_notes, monkeypatch):
    monkeypatch.chdir(three_notes.parent)
    commands = [
        ("source",),
        ("source", "lavender"),
        ("calendar",),
        ("calendar", "--month", "6"),
        ("bloom", "--date", "2024-06-15"),
        ("bloom", "--date", "2024-01-05"),
        ("note", "list", "--data-dir", "data"),
        ("note", "list", "--data-dir", "data", "--show-links"),
        ("note", "list", "--data-dir", "data", "--by-hive"),
    ]
    for command in commands:
        code, out, _ = run(capsys, *command)
        assert code == 0, command
        for line in out.splitlines():
            assert len(line) <= 80, (command, line)


def test_output_has_no_ansi_escapes(capsys, three_notes):
    _, out, _ = run(capsys, "note", "list", "--show-links")
    assert "\x1b" not in out
    _, out, _ = run(capsys, "calendar")
    assert "\x1b" not in out


def test_json_mode_is_parseable_and_matches_the_text_view(capsys, data_dir):
    code, out, _ = run(capsys, "bloom", "--date", "2024-06-15", "--json")
    assert code == 0
    payload = json.loads(out)
    assert payload["date"] == "2024-06-15"
    assert [source["id"] for source in payload["nectar_sources"]] == [
        source.id for source in bloomindex.sources_in_bloom(date(2024, 6, 15))
        if source.nectar_value > 0
    ]
    assert payload["pollen_only_sources"][0]["common_name"] == "Poppy"


def test_json_mode_for_notes(capsys, three_notes):
    code, out, _ = run(capsys, "note", "list", "--json")
    assert code == 0
    payload = json.loads(out)
    assert payload["count"] == 3
    first = payload["notes"][0]
    assert first["hive_label"] == "Back garden"
    assert first["linked_sources"]


# ---------------------------------------------------------------------------
# Store internals
# ---------------------------------------------------------------------------

def test_store_survives_a_reload_and_keeps_monotonic_ids(capsys, data_dir):
    add_note(capsys, data_dir, "H1", "2024-06-15", "First inspection.")
    add_note(capsys, data_dir, "H1", "2024-06-20", "Second inspection.")
    store = read_store(data_dir)
    assert [note["id"] for note in store["notes"]] == [1, 2]
    assert store["next_note_id"] == 3


def test_window_maths_handles_both_wrap_and_normal_windows():
    mahonia = next(source for source in bloomindex.SOURCES if source.id == "mahonia")
    assert bloomindex.in_bloom(mahonia, date(2024, 12, 25))
    assert bloomindex.in_bloom(mahonia, date(2024, 1, 2))
    assert not bloomindex.in_bloom(mahonia, date(2024, 1, 3))
    assert not bloomindex.in_bloom(mahonia, date(2024, 6, 15))
    lavender = next(source for source in bloomindex.SOURCES if source.id == "lavender")
    assert bloomindex.in_bloom(lavender, date(2024, 7, 1))
    assert not bloomindex.in_bloom(lavender, date(2024, 5, 1))


def test_invalid_store_structure_is_healed(capsys, data_dir):
    data_dir.mkdir(parents=True)
    (data_dir / "store.json").write_text('{"schema_version": 1}', encoding="utf-8")
    code, out, err = run(capsys, "note", "list")
    assert code == 0
    assert "unreadable" in err
    assert read_store(data_dir)["notes"] == []
    assert "No inspection notes yet." in out


# ---------------------------------------------------------------------------
# T8 - the README transcript is the output of the commands it documents
# ---------------------------------------------------------------------------

def parse_transcript(lines):
    """Split a console block into (argv, expected stdout) pairs."""
    commands = []
    argv = []
    output = []
    continuing = False
    for line in lines:
        if continuing:
            argv.extend(shlex.split(line.strip()))
            continuing = False
            continue
        if line.startswith("$ bloomindex "):
            if argv:
                commands.append((argv, "\n".join(output).rstrip("\n")))
            text = line[len("$ "):].rstrip()
            continuing = text.endswith("\\")
            argv = shlex.split(text.rstrip("\\"))[1:]
            output = []
            continue
        output.append(line)
    if argv:
        commands.append((argv, "\n".join(output).rstrip("\n")))
    return commands


def readme_console_block():
    readme = Path(bloomindex.__file__).resolve().parent / "README.md"
    text = readme.read_text(encoding="utf-8")
    start = text.index("```console") + len("```console")
    end = text.index("```", start)
    return text[start:end].strip("\n").splitlines()


def test_readme_transcript_matches_the_real_cli(capsys, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BLOOMINDEX_HOME", "./bloomindex-demo")
    commands = parse_transcript(readme_console_block())
    assert len(commands) >= 8
    for argv, expected in commands:
        code = bloomindex.main(list(argv))
        captured = capsys.readouterr()
        assert code == 0, (argv, captured.err)
        assert captured.out.rstrip("\n") == expected, argv


def test_every_flag_used_in_the_readme_is_documented(capsys, data_dir):
    flags = set()
    for argv, _expected in parse_transcript(readme_console_block()):
        flags.update(token for token in argv if token.startswith("--"))
    assert flags
    helps = [
        run(capsys, "--help")[1],
        run(capsys, "calendar", "--help")[1],
        run(capsys, "bloom", "--help")[1],
        run(capsys, "note", "add", "--help")[1],
        run(capsys, "note", "list", "--help")[1],
    ]
    for flag in flags:
        assert any(flag in help_text for help_text in helps), flag
