"""Run the v4 conformance examples in tests/conformance against the reference
parser.  The format of a case is described in tests/conformance/README.md."""
import json
from pathlib import Path

import pytest

from xdformat import xdown
from xdformat.xdfile import xdfile

DIR = Path(__file__).parent / "conformance"
CASES = sorted(p.stem for p in DIR.glob("*.xd"))

CASE_KEYS = {"description", "spec", "error", "metadata", "grid", "entries", "rebus",
             "solve", "clues", "notes", "design", "media"}
CLUE_KEYS = {"ref", "body", "answers", "metadata", "plain", "spans"}

def load(name):
    xd = (DIR / (name + ".xd")).read_text(encoding="utf-8")
    expected = json.loads((DIR / (name + ".json")).read_text(encoding="utf-8"))
    return xd, expected


def test_every_case_is_a_pair():
    assert CASES
    assert CASES == sorted(p.stem for p in DIR.glob("*.json"))


@pytest.mark.parametrize("name", CASES)
def test_case_is_well_formed(name):
    """Checks the case itself, not a parser."""
    xd, expected = load(name)
    assert "\r" not in xd
    assert set(expected) <= CASE_KEYS
    assert expected["description"] and expected["spec"]
    assert ("invalid" in name) == (expected.get("error") is True)
    if "error" in expected:
        assert set(expected) == {"description", "spec", "error"}

    grid = expected.get("grid")
    if grid:
        assert len({len(row) for row in grid}) == 1
    for entry in expected.get("entries", []):
        assert grid and entry["ref"][0] in "AD" and entry["length"] > 1
        down = entry["ref"][0] == "D"
        assert entry["row"] + (entry["length"] if down else 1) <= len(grid)
        assert entry["col"] + (1 if down else entry["length"]) <= len(grid[0])
    for rule in expected.get("rebus", []):
        assert all(len(option) == len(rule["keys"]) for option in rule["options"])
    solve = expected.get("solve", {})
    assert set(solve) <= {"accept", "reject"}
    for fill in solve.get("accept", []) + solve.get("reject", []):
        assert grid and [len(row) for row in fill] == [len(row) for row in grid]
        for fill_row, grid_row in zip(fill, grid):
            assert all((cell is None) == (ch in "#._") for cell, ch in zip(fill_row, grid_row))
    for clue in expected.get("clues", []):
        assert {"ref", "body", "answers"} <= set(clue) <= CLUE_KEYS
    design = expected.get("design")
    if design:
        assert set(design) == {"styles", "grid", "variants"}


def check(xd, expected):
    """Compare what xdformat read from a file with the expected parse."""
    if expected.get("error"):
        assert xd.check()
        return
    assert xd.check() == []

    if "metadata" in expected:
        for key, value in expected["metadata"].items():
            assert xd.get_header(key) == value
    if "grid" in expected:
        assert xd.grid == expected["grid"]
    if "notes" in expected:
        assert xd.notes.strip() == expected["notes"]
    if "entries" in expected:
        got = [dict(ref=e.ref, row=e.row, col=e.col, length=e.length) for e in xd.entries()]
        assert sorted(got, key=lambda e: (e["ref"][0], int(e["ref"][1:]))) == expected["entries"]
    if "rebus" in expected:
        in_grid = set("".join(xd.grid))
        got = [{"keys": list(rule.keys), "options": [list(option) for option in rule.options]}
               for rule in xd.rebus_rules() if in_grid & set(rule.keys)]
        assert got == expected["rebus"]
    for fill in expected.get("solve", {}).get("accept", []):
        assert xd.is_solved(fill), fill
    for fill in expected.get("solve", {}).get("reject", []):
        assert not xd.is_solved(fill), fill
    if "clues" in expected:
        assert len(xd.clues) == len(expected["clues"])
        for i, (clue, want) in enumerate(zip(xd.clues, expected["clues"])):
            assert (clue.ref, clue.body, clue.answers) == (want["ref"], want["body"], want["answers"])
            if "metadata" in want:
                assert {k.lower(): v for k, v in xd.clue_metadata.get(i, [])} == want["metadata"]
            if "plain" in want:
                assert xdown.to_plain(clue.body) == want["plain"]
            if "spans" in want:
                got = [{"type": span.type, "attrs": span.attrs()} for span in xdown.spans(clue.body, xdown.ATTRIBUTE_TYPES)]
                assert got == want["spans"]
    if "design" in expected:
        design = xd.design()
        assert set(design.styles) == set(expected["design"]["styles"])
        assert design.grid == expected["design"]["grid"]
        assert set(design.variants) == set(expected["design"]["variants"])
        for got, want in [(design.styles, expected["design"]["styles"])] + [
                (design.variants[modes], styles) for modes, styles in expected["design"]["variants"].items()]:
            assert set(got) == set(want)
            for ch, properties in want.items():
                assert {k: got[ch].get(k) for k in properties} == properties
    if "media" in expected:
        assert xd.media() == expected["media"]


@pytest.mark.parametrize("name", CASES)
def test_reference_parser(name):
    xd_text, expected = load(name)
    check(xdfile(xd_text, filename=name + ".xd"), expected)


@pytest.mark.parametrize("name", [name for name in CASES if "invalid" not in name])
def test_reference_parser_round_trip(name):
    """What the parser writes reads back as the same puzzle."""
    xd_text, expected = load(name)
    written = xdfile(xd_text, filename=name + ".xd").to_unicode()
    check(xdfile(written, filename=name + ".xd"), expected)
