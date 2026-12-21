"""The '## Design' section and its variants (spec 4.0)."""

from .errors import PuzzleParseError
from .xdown import QUOTES, skip_quoted, parse_rule_body

NOT_STYLE_CHARACTERS = set('.{},;:\'"')
MODES = {'dark', 'solved'}


class Design:
    """styles: {style character: {property: value as written}}.
    grid: the rows of the design grid.
    variants: {modes: styles} for each variant a 4.0 reader applies, the key
    being its modes in lowercase, sorted and joined by a space ('dark solved')."""
    def __init__(self):
        self.styles = {}
        self.grid = []
        self.variants = {}

    def cell(self, r, c, modes=()):
        """The properties of one cell, with the variants for these modes applied."""
        ch = self.grid[r][c] if r < len(self.grid) and c < len(self.grid[r]) else '.'
        properties = dict(self.styles.get(ch, {}))
        modes = {m.lower() for m in modes}
        for key in ('dark', 'solved', 'dark solved'):
            if set(key.split()) <= modes:
                properties.update(self.variants.get(key, {}).get(ch, {}))
        return {k: v for k, v in properties.items() if v != 'none'}


def is_style_character(s):
    return len(s) == 1 and not s.isspace() and s not in NOT_STYLE_CHARACTERS


def parse_definitions(text):
    """Read the style definitions at the start of a section.  Returns
    ({style character: properties}, the text after the last definition).
    A definition whose selector isn't a style character is ignored."""
    styles, pos = {}, 0
    while True:
        brace = text.find('{', pos)
        if brace < 0:
            break
        end = brace + 1
        while end < len(text) and text[end] != '}':
            end = skip_quoted(text, end) if text[end] in QUOTES else end + 1
        if end >= len(text):
            raise PuzzleParseError("a style definition is never closed: %s" % text[pos:brace].strip())
        properties = parse_rule_body(text[brace + 1:end])
        for selector in text[pos:brace].split(','):
            if is_style_character(selector.strip()):
                styles.setdefault(selector.strip(), {}).update(properties)
        pos = end + 1
    return styles, text[pos:]


def parse_design(text):
    """A Design from the text of the '## Design' section."""
    design = Design()
    design.styles, rest = parse_definitions(text)
    design.grid = [line.strip() for line in rest.splitlines() if line.strip()]
    return design


def add_variant(design, modes, text):
    """Add a '## Design: modes' section to a Design.  A variant with a mode
    this reader doesn't know is skipped."""
    modes = {m.lower() for m in modes.split()}
    if not modes or not modes <= MODES:
        return
    styles, rest = parse_definitions(text)
    if rest.strip():
        raise PuzzleParseError("a design variant has definitions and no design grid")
    variant = design.variants.setdefault(' '.join(sorted(modes)), {})
    for ch, properties in styles.items():
        variant.setdefault(ch, {}).update(properties)
