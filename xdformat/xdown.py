"""xdown, the inline markup of clue bodies and metadata values (spec 4.0),
and the 'key: value; key: value' rule body it shares with the Design section."""

import string

from .errors import PuzzleParseError

PUNCTUATION = set(string.punctuation)
TEXT_TYPES = set('/*_-~^=')  # italic, bold, underscore, strike, sub, super, small caps
ATTRIBUTE_TYPES = set('@!%')  # link, image, clip
QUOTES = '\'"'


class Literal:
    """{\\content\\}: content passed through untouched.  An empty one is a line break."""
    def __init__(self, content):
        self.content = content


class Span:
    """{Tcontent | attributes T}.  children holds strings, Spans and Literals.
    attributes is the text after the first '|', or None."""
    def __init__(self, type, children, attributes=None):
        self.type = type
        self.children = children
        self.attributes = attributes

    def attrs(self):
        """The attributes as a dict, with quotes and escapes resolved."""
        return {k: unquote(v) for k, v in parse_rule_body(self.attributes or '').items()}


def skip_quoted(text, i):
    """text[i] is a quote mark: the index just past its closing mark."""
    quote, i = text[i], i + 1
    while i < len(text):
        if text[i] == '\\':
            i += 2
        elif text[i] == quote:
            return i + 1
        else:
            i += 1
    raise PuzzleParseError("a quoted value is never closed: %s" % text)


def _parse(text, i, close=None, takes_attributes=False):
    """Parse from text[i] to the closing sequence, or to the end when there is
    none.  Returns (children, attributes, index after), or None when the
    closing sequence isn't found."""
    children, buf = [], []

    def flush():
        if buf:
            children.append(''.join(buf))
            del buf[:]

    while i < len(text):
        if close and text.startswith(close, i):
            flush()
            return children, None, i + len(close)
        ch = text[i]
        if close and takes_attributes and ch == '|':
            j = i + 1
            try:
                while j < len(text) and not text.startswith(close, j):
                    j = skip_quoted(text, j) if text[j] in QUOTES else j + 1
            except PuzzleParseError:
                return None
            if j >= len(text):
                return None
            flush()
            if children and isinstance(children[-1], str):
                children[-1] = children[-1].rstrip()
            return children, text[i + 1:j], j + len(close)
        if ch == '{' and i + 1 < len(text) and text[i + 1] in PUNCTUATION:
            type = text[i + 1]
            if type == '\\':
                end = text.find('\\}', i + 2)
                if end >= 0:
                    flush()
                    children.append(Literal(text[i + 2:end]))
                    i = end + 2
                    continue
            else:
                inner = _parse(text, i + 2, type + '}', type not in TEXT_TYPES)
                if inner:
                    flush()
                    children.append(Span(type, inner[0], inner[1]))
                    i = inner[2]
                    continue
        buf.append(ch)
        i += 1
    if close:
        return None
    flush()
    return children, None, i


def parse(text):
    """A string with xdown markup, as a list of strings, Spans and Literals.
    A '{' that opens no span is ordinary text."""
    return _parse(text, 0)[0]


def to_plain(text):
    """The text with its markup taken away: a span is its content, a literal
    is its content untouched, and an empty literal is a newline."""
    def plain(nodes):
        out = []
        for node in nodes:
            if isinstance(node, str):
                out.append(node)
            elif isinstance(node, Literal):
                out.append(node.content or '\n')
            else:
                out.append(plain(node.children))
        return ''.join(out)
    return plain(parse(text))


def spans(text, types=None):
    """Every Span in the text, in the order they open; with types, only those types."""
    found = []

    def walk(nodes):
        for node in nodes:
            if isinstance(node, Span):
                if types is None or node.type in types:
                    found.append(node)
                walk(node.children)
    walk(parse(text))
    return found


def check(text, media=None):
    """Errors in a string's links, images and clips, as a list of messages.
    media is the set of keys the Media section defines."""
    errors = []
    try:
        for span in spans(text, ATTRIBUTE_TYPES):
            attrs = span.attrs()
            if span.type in '!%':
                if ('src' in attrs) == ('ref' in attrs):
                    errors.append("an image or a clip takes src or ref, and not both: %s" % text)
                if 'ref' in attrs and attrs['ref'].lower() not in (media or ()):
                    errors.append("ref names '%s', which the Media section doesn't define" % attrs['ref'])
            if span.type == '%' and attrs.get('type') not in ('audio', 'video'):
                errors.append("a clip's type is 'audio' or 'video': %s" % text)
    except PuzzleParseError as e:
        errors.append(str(e))
    return errors


def split_outside_quotes(text, separator):
    """Split text on a one-character separator, except inside a quoted value."""
    parts, start, i = [], 0, 0
    while i < len(text):
        if text[i] in QUOTES:
            i = skip_quoted(text, i)
        elif text[i] == separator:
            parts.append(text[start:i])
            start = i = i + 1
        else:
            i += 1
    parts.append(text[start:])
    return parts


def parse_rule_body(text):
    """'key: value; key: value' as a dict, the values as written.  Whitespace
    around a key or a value is trimmed, and a later key overrides an earlier one."""
    properties = {}
    for part in split_outside_quotes(text, ';'):
        if not part.strip():
            continue
        if len(split_outside_quotes(part, ',')) > 1:
            raise PuzzleParseError("a comma is not a separator here: %s" % part.strip())
        key, colon, value = part.partition(':')
        if not colon or not key.strip():
            raise PuzzleParseError("expected 'key: value': %s" % part.strip())
        properties[key.strip().lower()] = value.strip()
    return properties


def unquote(value):
    """A value without its quote marks, with \\' \\" and \\\\ resolved."""
    if len(value) < 2 or value[0] not in QUOTES or value[-1] != value[0]:
        return value
    out, i, inner = [], 0, value[1:-1]
    while i < len(inner):
        if inner[i] == '\\' and i + 1 < len(inner) and inner[i + 1] in QUOTES + '\\':
            i += 1
        out.append(inner[i])
        i += 1
    return ''.join(out)
