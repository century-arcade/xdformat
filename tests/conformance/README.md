# xd v4 conformance examples

Each case is a pair of files: `name.xd`, a small v4 file, and `name.json`, what a reader gets from it.  The cases follow [doc/xd-format-v4.md](../../doc/xd-format-v4.md), and any parser can run them: nothing here depends on the Python package.

`tests/test_conformance.py` runs the reference parser against them.

## The expected parse

A `.json` file is an object.  `description` says what the case shows and `spec` names the section of the spec it comes from.  Every other key is a check, and a case has only the keys it is about: a key that is absent is not checked.

| Key | Value |
|---|---|
| `error` | `true`: the file breaks a rule the spec states. A reader reports an error; it doesn't have to refuse the file. A case with `error` has no other checks. A case without it has no errors. |
| `metadata` | Field values by key, the key in lowercase. Fields not listed are not checked. |
| `grid` | The rows of the grid, as written, without surrounding whitespace. |
| `entries` | Every entry in the grid: `ref` (`A` or `D` and its number), the `row` and `col` of its first cell counting from 0, and its `length` in cells. Across entries first, then Down, each by number. |
| `rebus` | The rules of the `Rebus` field whose keys are in the grid, in order. Each has its `keys` and its `options`, and an option is a list of strings, one per key. A rule with one key has one string per option. An empty cell is `""`. Escapes and parentheses are resolved. |
| `solve` | `accept` and `reject`: fills of the grid that are, and are not, solved under "Checking a solve". A fill is a list of rows, a row is a list of cells, and a cell is the string it holds, `""` when empty and `null` for a block. |
| `clues` | The clue lines in file order: `ref`, `body` and `answers`, an empty list for a line that states no answer. `body` is the text as written, markup included, without surrounding whitespace. |
| `clues[].metadata` | The clue's metadata values by key, the key in lowercase. |
| `clues[].plain` | The body as plain text: a text span, a link, an image or a clip is its content, a literal is its content untouched, `{\\}` is a newline, and a span of an unknown type is its content up to the first `\|`. |
| `clues[].spans` | The body's links, images and clips in the order they open: `type` (`@`, `!` or `%`) and `attrs`, with quotes and escapes resolved. |
| `notes` | For a file without headings, the text after the clues, its lines joined by a newline. |
| `design` | `styles`: the properties of each style character, values as written without surrounding whitespace. Every defined character is listed, and a property not listed is not checked. `grid`: the rows of the design grid. `variants`: the same for each variant a 4.0 reader applies, keyed by its modes in lowercase, sorted and joined by a space. |
| `media` | The entries of the Media section by key, the key in lowercase. |

## Adding a case

Keep a case to one rule, with the smallest grid that shows it.  Name it for its section and the rule, and put `invalid` in the name of a file that has an error.  These files are stored with LF line endings, and `clue-empty-answer-trailing-whitespace.xd` has trailing spaces that an editor may strip.
