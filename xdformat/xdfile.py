"""Core model, parser, and serializer for the .xd crossword format.

See doc/xd-format.md for the format specification.
"""

import re
import string
from collections import namedtuple

from . import design as xddesign
from . import rebus as xdrebus
from . import xdown
from .errors import Error, IncompletePuzzleParse, PuzzleParseError  # noqa: F401 (re-exported)
from .utils import parse_pathname, warn


REBUS_SEP = " "


UNKNOWN_CHAR = '?'  # an unfilled cell (v3 used '.')
BLOCK_CHAR = '#'
OPEN_CHAR = '_'
ASIAN_BLOCK_CHAR = '■'  # U+25A0
ASIAN_OPEN_CHAR = '＿'  # U+FF3F
DOT_BLOCK_CHAR = '.'  # spec 4.0: '.' is a block too
NON_ANSWER_CHARS = [BLOCK_CHAR, DOT_BLOCK_CHAR, OPEN_CHAR, ASIAN_BLOCK_CHAR, ASIAN_OPEN_CHAR]  # UNKNOWN_CHAR is a wildcard answer character
EOL = '\n'
SECTION_SEP = EOL + EOL

# Spec 2.0: a '## [Section Name]' line declares the lines after it as that
# section.  Names are case-insensitive; sections other than these are ignored.
SECTION_HEADING_RE = re.compile(r'^\s*##\s+(.+?)\s*$')
SECTION_NUMBERS = {'metadata': 1, 'grid': 2, 'clues': 3}
NOTES_SECTION = 4
PLACED_REFERENCE_RE = re.compile(r'^([AD])(\d+)$')
MEDIA_KEY_RE = re.compile(r'^[A-Za-z0-9_-]+$')
DESIGN_REF_RE = re.compile(r'\bref\(\s*([^)]*?)\s*\)')
BAR_CHARS = '.|-+'

# Spec 3.0: clue metadata, on the line after its clue: 'A1 ^Refs: A2 D4'.
# The reference has no '.', which is what tells it from a clue line.
CLUE_METADATA_RE = re.compile(r'^([A-Za-z][\w-]*|\d+)\s+\^([A-Za-z][\w-]*)\s*:\s*(.*)$')
HEADER_ORDER = ['title', 'author', 'editor', 'copyright', 'number', 'date',
                'relation', 'special', 'rebus', 'cluegroup', 'description', 'notes']


Entry = namedtuple('Entry', 'ref direction number row col length')


class Clue(tuple):
    """One clue line.  It unpacks as (pos, body, answer), as clues always
    have: pos is ("A", 21) for an Across or Down clue and ("", "1-2") for any
    other reference, and answer is the first answer or "".  The line as spec
    4.0 reads it is in .ref and .answers, a list that may be empty and may
    hold "" for an empty answer."""
    def __new__(cls, ref, body, answers):
        m = PLACED_REFERENCE_RE.match(ref)
        pos = (m.group(1), int(m.group(2))) if m else ("", ref)
        self = tuple.__new__(cls, (pos, body, answers[0] if answers else ""))
        self.ref = ref
        self.body = body
        self.answers = list(answers)
        return self


def parse_clue_line(line):
    """A clue line as a Clue: the reference runs to the first '.', the body
    to the first ' ~ ', and each answer is the first word after a ' ~ '.  A
    ' ~' that ends the line is an empty answer, listed last."""
    ref, dot, rest = line.partition(".")
    assert dot and ref.strip(), "no clue number: " + line
    rest = rest.rstrip()
    empty = rest.endswith(" ~") or rest == "~"
    if empty:
        rest = rest[:-1].rstrip()
    body, *after = rest.split(" ~ ")
    answers = [(part.split() or [""])[0] for part in after]
    if empty:
        answers.append("")
    return Clue(ref.strip(), body.strip(), answers)


def parse(fn):
    return xdfile(open(fn, encoding="utf-8").read(), filename=fn)


class xdfile:
    def __init__(self, xd_contents=None, filename=None):
        self.filename = filename
        self.headers = {}  # [key] -> value or list of values
        self.grid = []  # list of string rows
        self.clues = []  # list of (("A", 21), "{*Bold*}, {/italic/}, {_underscore_}, or {-overstrike-}", "MARKUP")
        self.clue_metadata = {}  # [index in self.clues] -> list of (key, value)
        self.notes = ""
        self.sections = []  # other sections of a file with headings, in order: [name, lines]

        if xd_contents:
            self.parse_xd(xd_contents)

    def __str__(self):
        return self.filename or "<unknown xd puzzle>"

    def width(self):
        return self.grid and len(self.grid[0]) or 0

    def height(self):
        return len(self.grid)

    # returns (w, h)
    def size(self):
        return (self.width(), self.height())

    def sizestr(self):
        return "%dx%d%s%s" % (self.width(), self.height(), self.get_header("Rebus") and "R" or "", self.get_header("Special") and "S" or "")

    def date(self):
        """The Date header. A puzzle's place in a collection (its publication
        id, an id built from its filename) is the collection's business, not
        the format's: for the gxd corpus see xdfile/ids.py in century-arcade/xd."""
        return self.get_header("Date")

    def iterdiffs(self, other):
        for k in set(self.headers.keys()) | set(other.headers.keys()):
            if self.get_header(k) != other.get_header(k):
                yield self.get_header(k), other.get_header(k)

        for a, b in zip(self.grid, other.grid):
            if a != b:
                yield a, b

        for a, b in zip(self.clues, other.clues):
            if a != b:
                yield a, b

    def diffs(self, other):
        return [(a, b) for a, b in self.iterdiffs(other)]

    def get_header(self, fieldname):
        v = self.headers.get(fieldname)
        if v is None:  # field keys are case-insensitive
            for k in self.headers:
                if k.lower() == fieldname.lower():
                    v = self.headers[k]
                    break
        assert v is None or isinstance(v, str), v
        return (v or "").strip()

    def set_header(self, fieldname, newvalue=None):
        if newvalue:
            newvalue = str(newvalue).strip()
            newvalue = " ".join(newvalue.splitlines())
            newvalue = newvalue.replace("\t", "  ")

            self.headers[fieldname] = newvalue
        else:
            if fieldname in self.headers:
                del self.headers[fieldname]

    def add_header(self, fieldname, value):
        if fieldname in self.headers:
            assert isinstance(self.headers[fieldname], list)
            self.headers[fieldname].append(value)
        else:
            self.headers[fieldname] = [value]

    def get_clue_for_answer(self, target):
        clues = []
        for pos, clue, answer in self.clues:
            if answer == target:
                clues.append(clue)

        if not clues:
            return None
        if clues and len(clues) > 1:
            warn("multiple clues for %s: %s" % (target, " | ".join(clues)))
        return clues[0]

    def get_clue(self, clueid):
        for pos, clue, answer in self.clues:
            posdir, n = pos
            if clueid == posdir + str(n):
                return clue

    def append_clue_break(self):
        self.clues.append((("", ""), "", ""))

    def cell(self, r, c):
        if r < 0 or c < 0 or r >= len(self.grid) or c >= len(self.grid[0]):
            return BLOCK_CHAR
        return self.grid[r][c]

    def is_redacted(self):
        # True when the puzzle's letter cells are all 'X' — typically a contest
        # puzzle published before answers were released. Useful for excluding
        # from grid/answer/clue analysis while still counting it in metadata.
        letters = ''.join(c for row in self.grid for c in row if c not in '#_.')
        return bool(letters) and all(c == 'X' for c in letters)

    def rebus_rules(self):
        """The rules of the Rebus field (spec 4.0), as a list of rebus.Rule.
        Raises PuzzleParseError for a field the grammar doesn't allow."""
        return xdrebus.parse_rebus(self.get_header("Rebus"))

    def rebus(self):
        """returns rebus dict of only special (non A-Z) characters: each key
        and what its cells hold in the solution"""
        try:
            return xdrebus.solutions(self.rebus_rules())
        except PuzzleParseError:
            pass

        # a field from before 4.0: rules split on spaces or commas
        r = {}
        for p in re.split(r'[ ,]', self.get_header("Rebus")):
            if not p:
                continue
            cellchar, _, replstr = p.partition("=")
            assert len(cellchar) == 1, (self.get_header("Rebus"), cellchar)
            r[cellchar] = replstr.strip()
        return r

    def iterclues(self):
        for pos, clue, answer in self.clues:
            if pos:  # skip cluegroup breaks
                yield "%s%s" % pos, clue, answer

    def numberedPuzzle(self):
        puzzle = []
        for r in range(self.height()):
            puzzle.append(['#' if c == '#' else None for c in self.grid[r]])

        for _, clue_num, _, r, c in self.iteranswers_full():
            puzzle[r][c] = clue_num

        return puzzle

    def section(self, name):
        """The text of a section other than metadata, grid, clues and notes,
        by its heading in any case, or None.  A heading that repeats gives
        the sections joined."""
        lines = [line for n, ls in self.sections if n.lower() == name.lower() for line in ls]
        if not any(n.lower() == name.lower() for n, _ in self.sections):
            return None
        return EOL.join(lines)

    def is_white(self, r, c):
        return self.cell(r, c) not in NON_ANSWER_CHARS

    def bars(self):
        """The rows of the Bars section, a block being '.', or None."""
        text = self.section("Bars")
        if text is None:
            return None
        rows = [line.strip().replace(BLOCK_CHAR, '.') for line in text.splitlines() if line.strip()]
        if [len(row) for row in rows] != [len(row) for row in self.grid]:
            raise PuzzleParseError("the Bars section is not the shape of the grid")
        for row in rows:
            for ch in row:
                if ch not in BAR_CHARS:
                    raise PuzzleParseError("'%s' in the Bars section" % ch)
        return rows

    def entries(self):
        """Every entry in the grid, as Entry(ref, direction, number, row, col,
        length), in the order the cells are numbered.  An entry is a run of
        two or more white cells that ends at a block, a spacer, the edge of
        the grid or a bar."""
        bars = self.bars()

        def joined(r, c, dr, dc):
            """whether (r, c) continues the run of the cell before it"""
            if not self.is_white(r, c) or not self.is_white(r - dr, c - dc):
                return False
            return not bars or bars[r][c] not in ('+', '-' if dr else '|')

        entries = []
        number = 0
        for r, row in enumerate(self.grid):
            for c in range(len(row)):
                if not self.is_white(r, c):
                    continue
                starts = []
                for direction, dr, dc in (("A", 0, 1), ("D", 1, 0)):
                    if joined(r, c, dr, dc):
                        continue
                    length = 1
                    while joined(r + dr * length, c + dc * length, dr, dc):
                        length += 1
                    if length > 1:
                        starts.append((direction, length))
                if starts:
                    number += 1
                    for direction, length in starts:
                        entries.append(Entry("%s%d" % (direction, number), direction, number, r, c, length))
        return entries

    def entry_cells(self, entry):
        dr, dc = (0, 1) if entry.direction == "A" else (1, 0)
        return [(entry.row + dr * i, entry.col + dc * i) for i in range(entry.length)]

    # generates: "A" or "D", clue_num, answer, r, c
    def iteranswers_full(self):
        # every cell's solution: a letter, or what its rebus key stands for.
        # A lowercase letter that isn't a declared key reads as its capital.
        rebus = {c: c.upper() for c in string.ascii_letters}
        rebus.update(self.rebus())

        for entry in self.entries():
            answer = "".join(rebus.get(self.cell(r, c), self.cell(r, c)) for r, c in self.entry_cells(entry))
            yield entry.direction, entry.number, answer, entry.row, entry.col

    def is_solved(self, fill):
        """Whether a fill solves the grid (spec 4.0, "Checking a solve").
        fill has the grid's shape: rows of cells, each the string the cell
        holds, "" when empty.  Blocks and unfilled ('?') cells are not checked."""
        held = {}
        for r, row in enumerate(self.grid):
            for c, ch in enumerate(row):
                if ch in NON_ANSWER_CHARS or ch == UNKNOWN_CHAR:
                    continue
                if ch in string.ascii_uppercase:
                    if fill[r][c] != ch:
                        return False
                else:
                    held.setdefault(ch, []).append(fill[r][c] or "")
        rules = self.rebus_rules()
        if set(held) - {key for rule in rules for key in rule.keys}:
            return False
        return all(xdrebus.rule_is_solved(rule, held) for rule in rules)

    def design(self):
        """The Design section and its variants as a design.Design, or None."""
        text = self.section("Design")
        if text is None:
            return None
        design = xddesign.parse_design(text)
        for name, lines in self.sections:
            if name.lower().startswith("design:"):
                xddesign.add_variant(design, name[len("design:"):], EOL.join(lines))
        return design

    def media(self):
        """The Media section as {key in lowercase: URI}."""
        media = {}
        for line in (self.section("Media") or "").splitlines():
            if not line.strip():
                continue
            key, colon, value = line.partition(":")
            key = key.strip()
            if not colon or not MEDIA_KEY_RE.match(key):
                raise PuzzleParseError("not a 'key: URI' line in the Media section: %s" % line.strip())
            if key.lower() in media:
                raise PuzzleParseError("'%s' is defined twice in the Media section" % key)
            media[key.lower()] = value.strip()
        return media

    def check(self):
        """What in the file breaks a rule of spec 4.0, as a list of messages.
        Reading a file doesn't refuse any of these."""
        errors = []

        def attempt(f):
            try:
                return f()
            except PuzzleParseError as e:
                errors.append(str(e))

        seen = set()
        for key, value in self.headers.items():
            if not isinstance(value, str) or key.lower() in seen:
                errors.append("the field '%s' is given more than once" % key)
            seen.add(key.lower())
        if errors:
            return errors

        if len({len(row) for row in self.grid}) > 1:
            errors.append("the grid's rows are not the same length")

        rules = attempt(self.rebus_rules)
        if rules is not None:
            declared = {key for rule in rules for key in rule.keys}
            for ch in sorted(set("".join(self.grid))):
                if ch not in string.ascii_uppercase and ch not in NON_ANSWER_CHARS and ch != UNKNOWN_CHAR and ch not in declared:
                    errors.append("'%s' is in the grid and not in the Rebus field" % ch)

        attempt(self.bars)
        media = attempt(self.media) or {}
        design = attempt(self.design)
        if design:
            if [len(row) for row in design.grid] != [len(row) for row in self.grid]:
                errors.append("the design grid is not the shape of the grid")
            for styles in [design.styles] + list(design.variants.values()):
                for properties in styles.values():
                    for value in properties.values():
                        for key in DESIGN_REF_RE.findall(value):
                            if key.lower() not in media:
                                errors.append("ref names '%s', which the Media section doesn't define" % key)

        for text in [v for v in self.headers.values()] + [body for pos, body, answer in self.clues] + [self.notes]:
            errors.extend(xdown.check(text, media))
        return errors

    def iteranswers(self):
        for direction, clue_num, answer, r, c in self.iteranswers_full():
            yield direction, clue_num, answer

    def get_answer(self, clueid):
        for pos, clue, answer in self.clues:
            posdir, n = pos
            if clueid == posdir + str(n):
                return answer

    @staticmethod
    def _heading_section(line):
        """Section number (1-3) for a '## Metadata/Grid/Clues' heading line,
        0 for any other heading, None if the line isn't a heading."""
        m = SECTION_HEADING_RE.match(line)
        if not m:
            return None
        return SECTION_NUMBERS.get(m.group(1).lower(), 0)

    @staticmethod
    def _implicit_sections(lines):
        """Yield (section, line) for a file without headings: sections are
        delineated by two or more blank lines, in a fixed order."""
        # placeholders, actual numbering starts at 1
        section = 0

        # fake blank line at top to allow leading actual blank lines before headers
        nblanklines = 2

        for line in lines:
            # leading whitespace is decorative
            line = line.strip()

            # collapse consecutive lines of whitespace into one line and start next group
            if not line:
                nblanklines += 1
                continue
            if nblanklines >= 2:
                section += 1
            nblanklines = 0
            yield section, line

    def _explicit_sections(self, lines):
        """Yield (section, line) for a file with '## Section' headings.
        Order in the file is unimportant, so metadata is yielded first, then
        grid, clues and notes.  Any other section is kept in self.sections
        with its lines as written, and lines before the first heading are
        ignored."""
        by_section = {1: [], 2: [], 3: [], NOTES_SECTION: []}
        section, other = 0, None
        for line in lines:
            m = SECTION_HEADING_RE.match(line)
            if m:
                name = " ".join(m.group(1).split())
                section = NOTES_SECTION if name.lower() == "notes" else SECTION_NUMBERS.get(name.lower(), 0)
                other = None
                if not section:
                    other = []
                    self.sections.append([name, other])
            elif other is not None:
                other.append(line.rstrip())
            elif section == NOTES_SECTION:
                by_section[section].append(line.rstrip())
            elif section and line.strip():
                by_section[section].append(line.strip())

        def trim(block):
            """drop the blank lines at either end"""
            while block and not block[0].strip():
                del block[0]
            while block and not block[-1].strip():
                del block[-1]

        for _, block in self.sections:
            trim(block)
        trim(by_section[NOTES_SECTION])
        for section in (1, 2, 3):
            for line in by_section[section]:
                yield section, line
        self.notes += "".join(line + EOL for line in by_section[NOTES_SECTION])

    def parse_xd(self, xd_contents):
        lines = xd_contents.splitlines()
        if any(self._heading_section(line) for line in lines):
            sectioned = self._explicit_sections(lines)
        else:
            sectioned = self._implicit_sections(lines)

        for section, line in sectioned:
            if section == 1:
                # headers first
                if ":" in line:
                    k, v = line.split(":", 1)
                    k, v = k.strip(), v.strip()

                    if k in self.headers:
                        if isinstance(self.headers[k], str):
                            self.headers[k] = [self.headers[k], v]
                        else:
                            self.headers[k].append(v)
                    else:
                        self.set_header(k, v)
                else:
                    self.notes += line + "\n"

            elif section == 2:
                assert self.headers, "no headers"
                # grid second
                self.grid.append(line)
            elif section == 3:
                m = CLUE_METADATA_RE.match(line)
                if m:
                    # belongs to the clue just above; metadata anywhere else
                    # is ignored here (xdlint reports it as XD021)
                    ref, key, value = m.groups()
                    if self.clues and ref == self.clues[-1].ref:
                        self.clue_metadata.setdefault(len(self.clues) - 1, []).append((key, value.strip()))
                    continue

                # across or down clues
                self.clues.append(parse_clue_line(line))
            else:  # anything remaining
                if line:
                    self.notes += line + EOL

    def iterheaders(self):
        def header_sort_key(item):
            if item[0].lower() not in HEADER_ORDER:
                return 1000

            return HEADER_ORDER.index(item[0].lower())

        for k, v in sorted(list(self.headers.items()), key=header_sort_key):
            yield k, v

    def to_unicode(self, emit_clues=True):
        # A file with a section besides metadata, grid, clues and notes needs
        # headings; any other file is written without them.
        headed = bool(self.sections)

        r = "## Metadata" + SECTION_SEP if headed else ""

        if self.headers:
            for k, v in self.iterheaders():
                assert isinstance(v, str), v

                r += "%s: %s" % (k, v)
                r += EOL
        else:
            r += "Title: %s" % parse_pathname(self.filename).base
            r += EOL

        r += EOL + "## Grid" + SECTION_SEP if headed else SECTION_SEP

        # grid (section 2)
        r += EOL.join(self.grid)
        r += EOL + EOL + "## Clues" + SECTION_SEP if headed else EOL + EOL + EOL

        # clues (section 3)
        if emit_clues:
            prevdir = None
            for i, (pos, clue, answer) in enumerate(self.clues):
                parsed = self.clues[i] if isinstance(self.clues[i], Clue) else None
                if not answer and not parsed:
                    r += EOL
                    continue

                cluedir, cluenum = pos
                if prevdir and prevdir != cluedir:  # Blank line between cluedirs
                    r += EOL
                prevdir = cluedir

                cluetext = (clue or "[XXX]").strip()
                cluetext = " ".join(cluetext.splitlines())
                if parsed:
                    # every answer, with an empty one written last as a closing ' ~'
                    r += "%s. %s" % (parsed.ref, " ".join(parsed.body.splitlines()))
                    r += "".join(" ~ " + a for a in parsed.answers if a)
                    r += " ~" if "" in parsed.answers else ""
                else:
                    r += "%s%s. %s ~ %s" % (cluedir, cluenum, cluetext, answer)
                r += EOL

                for key, value in self.clue_metadata.get(i, []):
                    r += "%s%s ^%s: %s" % (cluedir, cluenum, key, value)
                    r += EOL

            if self.notes and not headed:
                r += EOL + EOL
                r += self.notes

        if headed:
            for name, lines in self.sections + ([["Notes", self.notes.rstrip(EOL).split(EOL)]] if self.notes else []):
                r += EOL + "## %s" % name + SECTION_SEP + "".join(line + EOL for line in lines)
        else:
            r += EOL

        # some Postscript CE encodings can be caught here
        r = r.replace('\x91', "'")
        r = r.replace('\x92', "'")
        r = r.replace('\x93', '"')
        r = r.replace('\x94', '"')
        r = r.replace('\x96', '___')
        r = r.replace('\x85', '...')

        # these are always supposed to be double-quotes
        r = r.replace("''", '"')

        return r

    def transpose(self):
        def get_col(g, n):
            return "".join([r[n] for r in g])

        flipxd = xdfile()
        flipxd.filename = (self.filename or "unknown") + ".transposed"
        flipxd.headers = self.headers.copy()

        g = []
        for i in range(len(self.grid[0])):
            g.append(get_col(self.grid, i))

        flipxd.grid = g

        for posdir, posnum, answer in flipxd.iteranswers():
            clue = self.get_clue_for_answer(answer)
            if clue is None:  # '' might be the actual clue
                clue = '[XXX]'
            flipxd.clues.append(((posdir, posnum), clue, answer))

        flipxd.clues = sorted(flipxd.clues)
        return flipxd
