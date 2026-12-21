"""Run the v4 conformance examples in tests/conformance against the reference
parser.  The format of a case is described in tests/conformance/README.md."""
import json
from pathlib import Path

import pytest

from xdformat.xdfile import xdfile

DIR = Path(__file__).parent / "conformance"
CASES = sorted(p.stem for p in DIR.glob("*.xd"))

CASE_KEYS = {"description", "spec", "error", "metadata", "grid", "entries", "rebus",
             "solve", "clues", "notes", "design", "media"}
CLUE_KEYS = {"ref", "body", "answers", "metadata", "plain", "spans"}

# Cases the reference parser doesn't pass yet.  Each is an expected failure, and
# passing one fails the run until its name is taken off this list.
NOT_YET = set("""
bars-basic
bars-blocks-and-edges
bars-design-border-is-not-a-bar
bars-invalid-shape
clue-answer-first-word
clue-answer-not-in-slot
clue-empty-answer
clue-empty-answer-trailing-whitespace
clue-multiple-answers
clue-references
design-basic
design-invalid-comma-in-rule-body
design-invalid-grid-shape
design-rule-syntax
design-style-characters
design-variants
grid-blocks
grid-run-of-one
grid-spacer
grid-unfilled
grid-whitespace
media-basic
media-invalid-key-defined-twice
media-invalid-undefined-ref
metadata-invalid-duplicate-field
rebus-basic
rebus-case
rebus-direction
rebus-empty-cell
rebus-independent-rules
rebus-invalid-comma
rebus-invalid-empty-option
rebus-invalid-key-declared-twice
rebus-invalid-key-twice-in-rule
rebus-invalid-segment-count
rebus-invalid-undeclared-key
rebus-invalid-unknown-escape
rebus-linked
rebus-linked-empty
rebus-linked-segments
rebus-linked-shared-segment
rebus-literal-characters
rebus-options
rebus-schrodinger
rebus-whitespace
sections-headings-any-order
sections-implicit
xdown-attributes
xdown-invalid-clip-without-type
xdown-invalid-src-and-ref
xdown-literal
xdown-text-spans
xdown-unknown-span
""".split())


def load(name):
    xd = (DIR / (name + ".xd")).read_text(encoding="utf-8")
    expected = json.loads((DIR / (name + ".json")).read_text(encoding="utf-8"))
    return xd, expected


def test_every_case_is_a_pair():
    assert CASES
    assert CASES == sorted(p.stem for p in DIR.glob("*.json"))
    assert NOT_YET <= set(CASES)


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


def unsupported(what):
    pytest.fail("the reference parser doesn't expose %s yet" % what)


def check(xd_text, expected):
    """Compare what xdformat reads from xd_text with the expected parse.
    As the parser gains each v4 feature, read it here in place of unsupported()."""
    if expected.get("error"):
        with pytest.raises(Exception):
            xdfile(xd_text, filename="conformance.xd")
        return

    xd = xdfile(xd_text, filename="conformance.xd")

    if "metadata" in expected:
        headers = {k.lower(): v for k, v in xd.headers.items()}
        for key, value in expected["metadata"].items():
            assert headers.get(key) == value
    if "grid" in expected:
        assert xd.grid == expected["grid"]
    if "notes" in expected:
        assert xd.notes.strip() == expected["notes"]
    if "clues" in expected:
        got = [(pos, body, answer) for pos, body, answer in xd.clues if pos != ("", "")]
        assert len(got) == len(expected["clues"])
        for i, ((pos, body, answer), clue) in enumerate(zip(got, expected["clues"])):
            assert "%s%s" % pos == clue["ref"]
            assert body == clue["body"]
            assert ([answer] if answer else []) == clue["answers"]
            if "metadata" in clue:
                assert {k.lower(): v for k, v in xd.clue_metadata.get(i, [])} == clue["metadata"]
            for key in ("plain", "spans"):
                if key in clue:
                    unsupported("a clue's " + key)
    for key, what in [("entries", "entries with their cells"), ("rebus", "rebus rules"),
                      ("solve", "a solve check"), ("design", "the Design section"),
                      ("media", "the Media section")]:
        if key in expected:
            unsupported(what)


@pytest.mark.parametrize("name", [
    pytest.param(name, marks=pytest.mark.xfail(strict=True, reason="not implemented yet")) if name in NOT_YET else name
    for name in CASES
])
def test_reference_parser(name):
    xd_text, expected = load(name)
    check(xd_text, expected)
