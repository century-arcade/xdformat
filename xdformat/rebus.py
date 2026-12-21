"""The 'Rebus' field (spec 4.0): its grammar, and checking a fill against it.

    field   := rule (ws rule)*
    rule    := key "=" value ("|" value)*
             | key key+ "=" linked ("|" linked)+
    value   := text | "(" text? ")"
    linked  := segment+
    segment := char | escape | "(" text? ")"
    text    := (char | escape)+
    escape  := "\\" ("|" | "," | "(" | ")" | "\\")
"""

import re
from collections import namedtuple

from .errors import PuzzleParseError

ESCAPABLE = '|,()\\'
RESERVED_KEYS = '=|,()\\?'  # '?' is an unfilled cell, never a key

# keys: the rule's grid characters.  options: one tuple per option, holding one
# string per key.  A rule with one key has one string per option; an empty
# cell is ''.  The first option is the solution.
Rule = namedtuple('Rule', 'keys options')


def _split_options(value, rule):
    """Split a rule's right-hand side on each '|' that isn't escaped."""
    options, start, i = [], 0, 0
    while i < len(value):
        if value[i] == '\\':
            i += 2
        elif value[i] == '|':
            options.append(value[start:i])
            start = i = i + 1
        else:
            i += 1
    options.append(value[start:])
    return options


def _escape(option, i, rule):
    if i + 1 < len(option) and option[i + 1] in ESCAPABLE:
        return option[i + 1]
    raise PuzzleParseError("Rebus rule '%s': a backslash escapes only one of %s" % (rule, ' '.join(ESCAPABLE)))


def _segments(option, rule):
    """One option as a list of (string, was it in parentheses)."""
    segments, i = [], 0
    while i < len(option):
        ch = option[i]
        if ch == '\\':
            segments.append((_escape(option, i, rule), False))
            i += 2
        elif ch == '(':
            text, i = '', i + 1
            while i < len(option) and option[i] != ')':
                if option[i] == '\\':
                    text += _escape(option, i, rule)
                    i += 2
                elif option[i] in '(,':
                    raise PuzzleParseError("Rebus rule '%s': '%s' must be escaped" % (rule, option[i]))
                else:
                    text += option[i]
                    i += 1
            if i >= len(option):
                raise PuzzleParseError("Rebus rule '%s': '(' is never closed" % rule)
            segments.append((text, True))
            i += 1
        elif ch in '),':
            raise PuzzleParseError("Rebus rule '%s': '%s' must be escaped" % (rule, ch))
        else:
            segments.append((ch, False))
            i += 1
    return segments


def parse_rebus(field):
    """The rules of a Rebus field, as a list of Rule.  Raises PuzzleParseError
    for a field the grammar doesn't allow."""
    rules, seen = [], set()
    for text in re.split(r'[ \t]+', (field or '').strip()):
        if not text:
            continue
        keys, eq, value = text.partition('=')
        if not eq or not keys:
            raise PuzzleParseError("Rebus rule '%s' is not key=value" % text)
        for key in keys:
            if key in RESERVED_KEYS:
                raise PuzzleParseError("Rebus rule '%s': '%s' cannot be a key" % (text, key))
            if key in seen:
                raise PuzzleParseError("Rebus key '%s' is declared twice" % key)
            seen.add(key)

        options = []
        for option in _split_options(value, text):
            segments = _segments(option, text)
            if not segments:
                raise PuzzleParseError("Rebus rule '%s': an option can't be empty; an empty cell is '()'" % text)
            if len(keys) == 1:
                if any(grouped for _, grouped in segments) and len(segments) > 1:
                    raise PuzzleParseError("Rebus rule '%s': parentheses must hold the whole value" % text)
                options.append((''.join(s for s, _ in segments),))
            elif len(segments) != len(keys):
                raise PuzzleParseError("Rebus rule '%s': an option needs one segment per key" % text)
            else:
                options.append(tuple(s for s, _ in segments))
        if len(keys) > 1 and len(options) < 2:
            raise PuzzleParseError("Rebus rule '%s': a rule with several keys needs at least two options" % text)
        rules.append(Rule(tuple(keys), tuple(options)))
    return rules


def solutions(rules):
    """{key: the string its cells hold in the solution} for a list of rules."""
    return {key: rule.options[0][i] for rule in rules for i, key in enumerate(rule.keys)}


def rule_is_solved(rule, held):
    """Whether a rule is solved.  held is {key: [what each of its cells holds]}
    for the keys that are in the grid."""
    if len(rule.keys) == 1:
        accepted = {option[0] for option in rule.options}
        return all(cell in accepted for cell in held.get(rule.keys[0], []))
    return any(
        all(cell == option[i] for i, key in enumerate(rule.keys) for cell in held.get(key, []))
        for option in rule.options)
