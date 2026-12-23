"""Rebuild the update lines of an algorithm in a PDF, such as "θ_t ← θ_{t−1} − ...".

The reading order of a PDF loses hats and roots. TeX's fonts still tell where
each character stands: the main ones share one baseline, indices sit just below
it, and the line of a root shows how far it reaches. A line with anything
unexpected in it is left out.
"""
import re

from pdfminer.layout import LTChar, LTCurve

from src.symbols import GREEK

MATH_FONT = re.compile(r"(?:^|\+)CM(?:MI|SY|EX|R|BX|MIB|BSY)\d+$")
MAX_GAP = 15  # points between two symbols of one line
LATEX = {
    "←": r"\leftarrow", "−": "-", "·": r"\cdot", "∇": r"\nabla", "∞": r"\infty", "∗": "*",
    **{letter: "\\" + name for letter, name in GREEK.items()},
}
WORDS = {"max", "min", "sign", "log", "exp"}


def update_lines(page, visible=lambda char: True):
    """[(number of its "←" on the page, LaTeX)] of a pdfminer page, top to bottom."""
    chars, rules = [], []
    for item in _walk(page):
        if not isinstance(item, LTChar):
            if item.height < 1:
                rules.append(item)
        elif MATH_FONT.search(item.fontname) and (visible(item) or not item.get_text().isalnum()):
            chars.append(item)
    text = [c for c in _walk(page) if isinstance(c, LTChar) and not MATH_FONT.search(c.fontname)]
    arrows = [c for c in _walk(page) if isinstance(c, LTChar) and c.get_text() == "←"]
    found = [
        (_baseline(arrow), number, line) for number, arrow in enumerate(arrows)
        if arrow in chars and (line := _line(arrow, chars, text, rules))
    ]
    return [(number, line) for _, number, line in sorted(found, key=lambda f: -f[0])]


def _walk(item):
    if isinstance(item, (LTChar, LTCurve)):  # a drawn line is a curve too
        yield item
    elif hasattr(item, "__iter__"):
        for child in item:
            yield from _walk(child)


def _baseline(char):
    return char.matrix[5]


def _line(arrow, chars, text, rules):
    y = _baseline(arrow)
    near = [c for c in chars if -4 < _baseline(c) - y < 11]
    is_extension = {id(c): "CMEX" in c.fontname for c in near}
    main = sorted(
        (c for c in near if abs(_baseline(c) - y) < 0.4 and not is_extension[id(c)]),
        key=lambda c: c.x0,
    )
    words = [c for c in text if abs(_baseline(c) - y) < 0.4 and c.get_text().strip()]
    main = _run(main, main.index(arrow), words, near)
    if not main or main[0] is arrow or main[-1] is arrow:
        return None
    left, right = main[0].x0, main[-1].x1 + 12
    accents = [c for c in main if c.get_text() in "ˆ¯˜"]
    main = [c for c in main if c not in accents]

    parts = [_name(c) for c in main]
    # Letters of the upright font are the name of a function.
    for m in re.finditer(r"[a-z]{2,}", "".join(
        c.get_text() if "+CMR" in c.fontname and c.get_text().isalpha() else " " for c in main
    )):
        if m[0] not in WORDS:
            return None
        parts[m.start():m.end()] = ["\\" + m[0], *[""] * (len(m[0]) - 1)]
    if None in parts:
        return None

    def base_of(char):
        """The main character that an accent is drawn over."""
        middle = (char.x0 + char.x1) / 2
        return min(range(len(main)), key=lambda i: abs((main[i].x0 + main[i].x1) / 2 - middle))

    for c in accents:
        i = base_of(c)
        parts[i] = {"ˆ": r"\hat", "¯": r"\bar", "˜": r"\tilde"}[c.get_text()] + f"{{{parts[i]}}}"
    low, high, used = {}, {}, {id(c) for c in main}
    for c in sorted(near, key=lambda c: c.x0):
        shift = _baseline(c) - y
        if not left <= c.x0 <= right:
            continue
        if is_extension[id(c)] and abs(shift) < 1 and c.get_text() in "bcdefg":
            i = base_of(c)
            parts[i] = (r"\hat" if c.get_text() in "bcd" else r"\tilde") + f"{{{parts[i]}}}"
            used.add(id(c))
        elif c.size < arrow.size * 0.85 and (-4 < shift < -0.8 or 2 < shift < 5):
            before = [i for i, m in enumerate(main) if m.x0 < c.x0]
            if not before or c.x0 - main[before[-1]].x1 > MAX_GAP:
                continue
            # A small character after an operator belongs to a fraction or a sum.
            if _name(c) is None or not re.search(r"[\w)\]|}]$", parts[before[-1]]):
                return None
            if parts[before[-1]] in (r"\leftarrow", r"\cdot"):
                return None
            (low if shift < 0 else high).setdefault(before[-1], []).append(_name(c))
    for i in range(len(main)):
        for mark, found in (("_", low.get(i)), ("^", high.get(i))):
            if found:
                parts[i] += f"{mark}{{{_join(found)}}}"

    for root in near:
        if root.get_text() != "√" and not (is_extension[id(root)] and root.get_text() in "pqrs"):
            continue
        over = [r for r in rules if abs(r.x0 - root.x1) < 1.5 and 5 < r.y0 - y < 14]
        if not over or not left <= root.x0 <= right:
            continue
        inside = [
            i for i, c in enumerate(main) if over[0].x0 - 1 < (c.x0 + c.x1) / 2 < over[0].x1 + 1
        ]
        if not inside:
            return None
        used |= {id(root), id(over[0])}
        parts[inside[0]] = r"\sqrt{" + parts[inside[0]]
        parts[inside[-1]] += "}"
    # Sums, large brackets and the lines of fractions.
    if any(
        id(item) not in used and left <= item.x0 <= right - 12
        and (item.y1 > y + 1 and item.y0 < y + 5)
        for item in [*(c for c in near if is_extension[id(c)]), *rules]
    ):
        return None
    line = _join(p for p in parts if p)
    return line if line.count("(") == line.count(")") else None


def _run(main, arrow, words, near):
    """The characters around the arrow, up to a gap or a word of the text."""
    def broken(a, b):
        # The index of a, such as "t−1", is part of what stands between them.
        end = max([a.x1, *(c.x1 for c in near if a.x0 <= c.x0 < b.x0)])
        return b.x0 - end > MAX_GAP or any(a.x0 < w.x0 < b.x0 for w in words)

    start = end = arrow
    while start and not broken(main[start - 1], main[start]):
        start -= 1
    while end + 1 < len(main) and not broken(main[end], main[end + 1]):
        end += 1
    # A word right after the last symbol is part of the formula, unless it opens
    # a comment such as "(Update parameters)".
    after = min((w for w in words if w.x0 > main[end].x0), key=lambda w: w.x0, default=None)
    if after and after.get_text() not in "(,.;:" and after.x0 - main[end].x1 < 8:
        return []
    return main[start:end + 1]


def _name(char):
    text = char.get_text()
    if text == "(cid:15)" and "CMMI" in char.fontname:
        return r"\epsilon"
    if text in LATEX:
        return LATEX[text]
    return text if re.fullmatch(r"[a-zA-Z0-9()\[\]+=/|,.*]", text) else None


def _join(parts):
    return re.sub(r"(\\[a-zA-Z]+) (?![a-zA-Z])", r"\1", " ".join(parts)).replace("( ", "(")
