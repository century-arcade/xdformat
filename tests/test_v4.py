"""Spec 4.0 behavior of the reference parser that the conformance examples in
tests/conformance don't pin down."""
import textwrap

from xdformat import Clue, xdfile, xdown


def parse(text):
    return xdfile(textwrap.dedent(text), filename="test2024-01-01.xd")


def test_clue_unpacks_as_it_always_has():
    xd = parse("""\
        Title: T


        C1NE


        A1. Sugar ___ ~ CONE ~ CANE
        1-2. Not placed ~ X
    """)
    assert xd.clues == [(("A", 1), "Sugar ___", "CONE"), (("", "1-2"), "Not placed", "X")]
    assert xd.clues[0].answers == ["CONE", "CANE"]
    assert xd.clues[1].ref == "1-2"


def test_a_clue_built_by_hand_is_written_like_a_parsed_one():
    xd = xdfile()
    xd.set_header("Title", "T")
    xd.grid = ["AB"]
    xd.clues = [(("A", 1), "Old style", "AB"), Clue("A1", "No answer", []), Clue("A1", "Two or none", ["AB", ""])]
    assert xd.to_unicode().splitlines()[-4:-1] == ["A1. Old style ~ AB", "A1. No answer", "A1. Two or none ~ AB ~"]


def test_rebus_field_from_before_v4_still_reads():
    xd = parse("""\
        Title: T
        Rebus: 1=OIL,2=WATER


        A12B


        A1. x ~ AOILWATERB
    """)
    assert xd.rebus() == {"1": "OIL", "2": "WATER"}
    assert xd.get_answer("A1") == "AOILWATERB"
    assert [a for _, _, a in xd.iteranswers()] == ["AOILWATERB"]
    assert xd.check()


def test_field_keys_are_case_insensitive():
    xd = parse("""\
        title: T
        REBUS: 1=ONE


        A1


        A1. x ~ AONE
    """)
    assert xd.get_header("Title") == "T"
    assert xd.rebus() == {"1": "ONE"}


def test_design_cell_applies_variants_in_order():
    xd = parse("""\
        ## Metadata
        Title: T
        ## Grid
        AB
        ## Clues
        A1. x ~ AB
        ## Design
        R { background: #FF69B4; decoration: circle }

        R.
        ## Design: dark
        R { background: #C71585 }
        ## Design: dark solved
        R { decoration: none }
    """)
    design = xd.design()
    assert design.cell(0, 0) == {"background": "#FF69B4", "decoration": "circle"}
    assert design.cell(0, 0, ["dark"]) == {"background": "#C71585", "decoration": "circle"}
    assert design.cell(0, 0, ["Solved", "dark"]) == {"background": "#C71585"}
    assert design.cell(0, 1, ["dark"]) == {}


def test_whitespace_before_attributes_is_not_content():
    # The spec's examples put spaces around the '|'.
    assert xdown.to_plain("See {@the notes | href: https://example.com@}") == "See the notes"


def test_an_unclosed_span_is_ordinary_text():
    assert xdown.to_plain("Set {/ of {braces}") == "Set {/ of {braces}"
    assert xdown.to_plain("Costs {$5 | it's a lot") == "Costs {$5 | it's a lot"
