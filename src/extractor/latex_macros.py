"""Expand a paper's own simple macros, which KaTeX does not know about."""
import re
from dataclasses import dataclass

MAX_PASSES = 8
MAX_CHARS = 20_000  # stops macros that expand into ever larger text

DEFINITION = re.compile(
    r"\\(?P<kind>(?:re)?newcommand|providecommand|DeclareRobustCommand"
    r"|DeclareMathOperator|def)\*?\s*"
    r"(?:\{\s*(?P<braced>\\(?:[a-zA-Z]+|.))\s*\}|(?P<bare>\\(?:[a-zA-Z]+|.)))\s*"
)

LET = re.compile(r"\\let\s*(\\[a-zA-Z]+)\s*=?\s*(\\[a-zA-Z]+)(?![a-zA-Z@])")


@dataclass
class Macro:
    body: str
    args: int = 0
    default: str | None = None


def read_group(text, start):
    """Read the {group} at `start`. Returns (content, end) or (None, start)."""
    if start >= len(text) or text[start] != "{":
        return None, start
    depth, i = 0, start
    while i < len(text):
        if text[i] == "\\":
            i += 2
            continue
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        i += 1
        if depth == 0:
            return text[start + 1:i - 1], i
    return None, start


def read_macros(text):
    macros = {}
    for m in DEFINITION.finditer(text):
        name, pos = m["braced"] or m["bare"], m.end()
        args, default = 0, None
        if m["kind"] == "def":
            params = re.compile(r"(?:#\d)*").match(text, pos)
            args, pos = len(params[0]) // 2, params.end()
        elif m["kind"] != "DeclareMathOperator":
            count = re.compile(r"\[(\d)\]\s*").match(text, pos)
            if count:
                args, pos = int(count[1]), count.end()
                optional = re.compile(r"\[([^\]]*)\]\s*").match(text, pos)
                if optional:
                    default, pos = optional[1], optional.end()
        body, _ = read_group(text, pos)
        if body is None or "@" in body:  # "@" means page layout, not notation
            continue
        if m["kind"] == "DeclareMathOperator":
            star = "*" if text[m.start():m.end()].count("*") else ""
            body = rf"\operatorname{star}{{{body}}}"
        if re.search(re.escape(name) + r"(?![a-zA-Z])", body):  # self-reference would never finish expanding
            continue
        macros[name] = Macro(body, args, default)
    # "\\let\\old\\nabla \\renewcommand{\\nabla}{\\old\\mkern-1mu}": \\old is the real \\nabla, and
    # the new one only looks different. Other uses of \\let depend on their order.
    for m in LET.finditer(text):
        new, old = m[1], m[2]
        if new not in macros and old in macros and not macros[old].args and re.search(
            re.escape(new) + r"(?![a-zA-Z])", macros[old].body
        ):
            del macros[old]
            macros[new] = Macro(old)
    return macros


class _TooLong(Exception):
    pass


class _Text:
    """Joins pieces, keeping a command apart from a letter that follows it."""

    def __init__(self, max_chars):
        self.parts, self.room, self.end = [], max_chars, ""

    def add(self, piece):
        if not piece:
            return
        if piece[0].isalpha() and re.search(r"\\[a-zA-Z]+$", self.end):
            piece = " " + piece
        self.room -= len(piece)
        if self.room < 0:
            raise _TooLong
        self.parts.append(piece)
        self.end = (self.end + piece)[-40:]

    def __str__(self):
        return "".join(self.parts)


def expand(text, macros, max_chars=MAX_CHARS):
    if not macros:
        return text
    names = sorted(map(re.escape, macros), key=len, reverse=True)
    pattern = re.compile("|".join(
        n + r"(?![a-zA-Z])" if n[-1].isalpha() else n for n in names
    ))
    for _ in range(MAX_PASSES):
        try:
            expanded = _expand_once(text, macros, pattern, max_chars)
        except _TooLong:
            break
        if expanded == text:
            break
        text = expanded
    return text


def _expand_once(text, macros, pattern, max_chars):
    out, pos = _Text(max_chars), 0
    while m := pattern.search(text, pos):
        macro, end, values = macros[m[0]], m.end(), []
        if macro.default is not None:
            optional = re.compile(r"\s*\[([^\]]*)\]").match(text, end)
            values.append(optional[1] if optional else macro.default)
            end = optional.end() if optional else end
        while len(values) < macro.args:
            end = re.compile(r"\s*").match(text, end).end()
            value, after = read_group(text, end)
            if value is None:  # \foo x takes a single token
                token = re.compile(r"\\[a-zA-Z]+|\\.|[^\\]").match(text, end)
                if not token:
                    break
                value, after = token[0], token.end()
            values.append(value)
            end = after
        out.add(text[pos:m.start()])
        # Odd items are the argument numbers.
        for i, piece in enumerate(re.split(r"#(\d)", macro.body)):
            if i % 2:
                n = int(piece)
                piece = values[n - 1] if 0 < n <= len(values) else ""
            out.add(piece)
        pos = end
    out.add(text[pos:])
    return str(out)
