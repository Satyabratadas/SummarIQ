"""Compare two update equations term by term.

A right-hand side becomes a sum of products, so "θ − η(α m + λθ)" and
"θ − ηα m − ηλθ" are the same, and an extra term or factor can be named.
Everything the reader does not know raises Unreadable; nothing is guessed.

A sum is {term: number}. A term is a frozenset of (atom, exponent). An atom is
the name of a symbol, or a tuple for something that stays closed, such as a sum
in a denominator.
"""
import re
from fractions import Fraction

from src.symbols import GREEK

MAX_TERMS = 64
MAX_DEPTH = 25
FUNCTIONS = {"\\phi", "\\psi", "\\Pi", "f"}  # "φ(x)" is not a product
TOKEN = re.compile(
    r"<\d+>|\d+(?:\.\d+)?|\\[a-zA-Z]+|[a-zA-Z]|\\[|{}]|\|\||[-+*/^_(){}\[\],|]"
)
ADDED, REMOVED = "#2da44e", "#e5534b"  # readable on light and dark pages
ENDS = {"+", "-", ")", "}", "]", ",", "\\}"}
ONE = frozenset()


class Unreadable(ValueError):
    pass


def parse(text, symbols):
    """The sum for canonical text such as "<0>-<1><2>/(\\sqrt{<3>}+<4>)"."""
    tokens = TOKEN.findall(text)
    if "".join(tokens) != text or not tokens:
        raise Unreadable(text)
    reader = _Reader(tokens, symbols)
    result = reader.sum(0)
    if reader.peek():
        raise Unreadable(text)
    return result


class _Reader:
    def __init__(self, tokens, symbols):
        self.tokens, self.symbols, self.at = tokens, symbols, 0
        self.bars = []  # the norms that are open here

    def peek(self):
        return self.tokens[self.at] if self.at < len(self.tokens) else ""

    def next(self, expected=None):
        token = self.peek()
        if not token or expected and token != expected:
            raise Unreadable(token)
        self.at += 1
        return token

    def sum(self, depth):
        if depth > MAX_DEPTH:
            raise Unreadable("too deep")
        total, sign = {}, 1
        if self.peek() in ("+", "-"):
            sign = -1 if self.next() == "-" else 1
        while True:
            total = add(total, self.product(depth), sign)
            # "x {+ y}": the braces only group what a colour box had around it.
            while self.starts_group():
                self.next("{")
                total = add(total, self.sum(depth + 1))
                self.next("}")
            if self.peek() not in ("+", "-"):
                return total
            sign = -1 if self.next() == "-" else 1

    def starts_group(self):
        return self.tokens[self.at:self.at + 2] in (["{", "+"], ["{", "-"])

    def product(self, depth):
        result = self.factor(depth)
        while (token := self.peek()) and token not in ENDS and not self.starts_group():
            if self.bars and token == self.bars[-1]:
                break
            if token == "/":
                self.next()
                bare = self.peek()[:1] == "<" or self.peek()[:1].isdigit()
                result = multiply(result, power(self.factor(depth), Fraction(-1)))
                if bare and self.peek()[:1] == "<":
                    raise Unreadable("a/bc")  # a/(bc) or (a/b)c
            else:
                if token == "*":
                    self.next()
                result = multiply(result, self.factor(depth))
        return result

    def factor(self, depth):
        base = self.atom(depth + 1)
        if self.peek() != "^":
            return base
        self.next()
        exponent = self.group() if self.peek() == "{" else [self.next()]
        text = re.sub(r"<(\d+)>", lambda m: self.symbols[int(m[1])], "".join(exponent))
        if re.fullmatch(r"[1-9]|1/2", text):
            return power(base, Fraction(text))
        return {frozenset({(("power", _freeze(base), text), Fraction(1))}): Fraction(1)}

    def atom(self, depth):
        token = self.next()
        if token in ("(", "{", "["):
            inside = self.sum(depth)
            self.next({"(": ")", "{": "}", "[": "]"}[token])
            return inside
        if token[0].isdigit():
            number = Fraction(token)
            return {ONE: number} if number else {}
        if token in ("|", "||", "\\|"):
            self.bars.append(token)
            inside = self.sum(depth)
            self.next(self.bars.pop())
            return _closed("norm", inside)
        if token[0] == "<":
            name = self.symbols[int(token[1:-1])]
            base = name.partition("_")[0]
            if base in FUNCTIONS and self.peek() in ("(", "[", "_"):
                # "\\Pi_F(x)": the projection on the set F.
                return self.function(base if base == "\\Pi" else name, depth)
            called = "".join(self.tokens[self.at:self.at + 3])
            if name[0] != "\\" and re.fullmatch(r"\(<\d+>\)", called):
                raise Unreadable(name)  # "L(θ)" is hardly a product
            return {frozenset({(name, Fraction(1))}): Fraction(1)}
        if token in ("\\frac", "\\dfrac", "\\tfrac"):
            above = self.braces(depth)
            return multiply(above, power(self.braces(depth), Fraction(-1)))
        if token == "\\sqrt":
            degree = 2
            if self.peek() == "[":  # "\\sqrt[3]{x}"
                self.next()
                degree = self.next()
                if not re.fullmatch("[2-9]", degree):
                    raise Unreadable("root")
                self.next("]")
            return power(self.braces(depth), Fraction(1, int(degree)))
        if token[0] == "\\" and token[1:].isalpha() and token != "\\nabla":
            return self.function(token, depth)
        raise Unreadable(token)

    def braces(self, depth):
        if self.peek() != "{":  # "\\frac{a}b"
            return self.atom(depth)
        self.next()
        inside = self.sum(depth)
        self.next("}")
        return inside

    def function(self, name, depth):
        if self.peek() == "_":
            self.next()
            self.group() if self.peek() == "{" else self.next()
        opened = self.next()
        closing = {"(": ")", "[": "]", "\\{": "\\}"}.get(opened)
        if not closing:
            raise Unreadable(name)
        arguments = [self.sum(depth)]
        while self.peek() == ",":
            self.next()
            arguments.append(self.sum(depth))
        self.next(closing)
        return _closed(name, *arguments)

    def group(self):
        """The tokens of a balanced {group}, unread."""
        self.next("{")
        inside, depth = [], 1
        while depth:
            token = self.next()
            depth += {"{": 1, "}": -1}.get(token, 0)
            inside.append(token)
        return inside[:-1]


def add(a, b, sign=1):
    total = dict(a)
    for term, number in b.items():
        total[term] = total.get(term, 0) + sign * number
        if not total[term]:
            del total[term]
    if len(total) > MAX_TERMS:
        raise Unreadable("too long")
    return total


def multiply(a, b):
    total = {}
    for x, m in a.items():
        for y, n in b.items():
            exponents = dict(x)
            for atom, exponent in y:
                exponents[atom] = exponents.get(atom, 0) + exponent
            term = frozenset((k, v) for k, v in exponents.items() if v)
            total = add(total, {term: m * n})
    return total


def power(base, exponent):
    if not base:
        raise Unreadable("zero")
    if len(base) == 1:
        (term, number), = base.items()
        if number == 1 or exponent.denominator == 1:
            raised = frozenset((atom, e * exponent) for atom, e in term)
            return {raised: number ** int(exponent) if number != 1 else Fraction(1)}
    return {frozenset({(("sum", _freeze(base)), exponent)}): Fraction(1)}


def _freeze(total):
    return frozenset(total.items())


def _closed(name, *arguments):
    return {frozenset({((name, *map(_freeze, arguments)), Fraction(1))}): Fraction(1)}


def single_function(total):
    """(name, argument) when the whole side is one function of one argument."""
    if len(total) == 1:
        (term, number), = total.items()
        if number == 1 and len(term) == 1:
            (atom, exponent), = term
            if isinstance(atom, tuple) and exponent == 1 and len(atom) == 2 and atom[0][0] == "\\":
                return atom[0], dict(atom[1])
    return None


def _pair(a, b):
    """(pairs of terms that are one term changed, terms only in a, only in b)."""
    # Terms with another number in front count as removed and added.
    left = [t for t in a if a[t] != b.get(t)]
    right = [t for t in b if b[t] != a.get(t)]
    close = sorted(
        ((len(x & y), i, j) for i, x in enumerate(left) for j, y in enumerate(right)),
        key=lambda p: -p[0],
    )
    pairs, used_x, used_y = [], set(), set()
    for common, i, j in close:
        x, y = left[i], right[j]
        if i in used_x or j in used_y or a[x] != b[y]:
            continue
        if not common or common * 2 < max(len(x), len(y)):
            continue
        used_x.add(i)
        used_y.add(j)
        pairs.append((x, y))
    return (
        pairs, [x for i, x in enumerate(left) if i not in used_x],
        [y for j, y in enumerate(right) if j not in used_y],
    )


def compare(a, b):
    """How `b` differs from `a`: [(change, LaTeX, the term it is in or None)].

    The changes are "term added", "term removed", "factor added" and "factor
    removed". Two terms are the same one changed when at least half of them is equal.
    """
    pairs, only_a, only_b = _pair(a, b)
    changes = []
    for x, y in pairs:
        # The unchanged factors are enough to recognise the term.
        where = term_latex(x & y, 1)
        for name, factors in (("factor removed", x - y), ("factor added", y - x)):
            if factors:
                changes.append((name, term_latex(factors, 1), where))
    changes += [("term removed", term_latex(x, a[x], signed=True), None) for x in only_a]
    changes += [("term added", term_latex(y, b[y], signed=True), None) for y in only_b]
    return changes


def marked(a, b):
    """Both sides as LaTeX, with what only one of them has in colour."""
    pairs, only_a, only_b = _pair(a, b)
    in_a = {x: x - y for x, y in pairs} | dict.fromkeys(only_a, frozenset())
    in_b = {y: y - x for x, y in pairs} | dict.fromkeys(only_b, frozenset())
    return _marked_sum(a, in_a, only_a, REMOVED), _marked_sum(b, in_b, only_b, ADDED)


def _marked_sum(total, factors, whole, colour):
    shown = []
    # Positive terms first: "θ − α m", not "−α m + θ".
    for term in sorted(total, key=lambda t: (total[t] < 0, _order(t))):
        if term in whole:
            shown.append(coloured(term_latex(term, total[term], signed=True), colour))
        else:
            only = factors.get(term, frozenset())
            shown.append(term_latex(term, total[term], signed=True, only=only, colour=colour))
    return re.sub(r"^((?:\\textcolor\{#\w+\}\{)?)\+ ", r"\1", " ".join(shown)) or "0"


def sum_latex(total):
    shown = " ".join(term_latex(t, total[t], signed=True) for t in sorted(total, key=_order))
    return re.sub(r"^\+ ", "", shown) or "0"


def term_latex(term, number, signed=False, only=frozenset(), colour=""):
    """One term. The factors in `only` are shown in `colour`."""
    above, below = [], []
    for atom, exponent in sorted(term, key=lambda f: _order_atom(f[0])):
        shown = _factor_latex(atom, abs(exponent))
        if (atom, exponent) in only:
            shown = coloured(shown, colour)
        (above if exponent > 0 else below).append(shown)
    size = abs(number)
    if size.numerator != 1 or not above:
        above.insert(0, str(size.numerator))
    if size.denominator != 1:
        below.insert(0, str(size.denominator))
    text = " ".join(above)
    if below:
        under = " ".join(below)
        if len(below) == 1:  # a fraction needs no brackets around its lower part
            under = re.sub(r"^(\\textcolor\{#\w+\}\{)?\\left\((.*)\\right\)(\})?$",
                           lambda m: (m[1] or "") + m[2] + (m[3] or ""), under)
        text = rf"\frac{{{text}}}{{{under}}}"
    sign = "-" if number < 0 else "+" if signed else ""
    return f"{sign} {text}".strip()


def _factor_latex(atom, exponent):
    if isinstance(atom, str):
        # "T_{\\text{warmup}}" was read as "T_{\\warmup}".
        shown = re.sub(r"_\{\\(?!infty|max|min)([a-z]{4,})\}", lambda m: (
            m[0] if m[1] in GREEK.values() else rf"_{{\text{{{m[1]}}}}}"
        ), atom)
    elif atom[0] == "sum":
        shown = rf"\left({sum_latex(dict(atom[1]))}\right)"
    elif atom[0] == "power":
        inside = sum_latex(dict(atom[1]))
        shown = f"{{{inside}}}^{{{atom[2]}}}"
    elif atom[0] == "norm":
        shown = rf"\|{sum_latex(dict(atom[1]))}\|"
    else:
        name = function_latex(atom[0])
        arguments = ", ".join(sum_latex(dict(argument)) for argument in atom[1:])
        shown = rf"{name}\left({arguments}\right)"
    if exponent == 1:
        return shown
    if exponent == Fraction(1, 2):
        return rf"\sqrt{{{shown}}}"
    if exponent.numerator == 1 and exponent != 1:
        return rf"\sqrt[{exponent.denominator}]{{{shown}}}"
    return f"{{{shown}}}^{{{exponent}}}"


def function_latex(name):
    return name if name.partition("_")[0] in FUNCTIONS else rf"\text{{{name[1:]}}}"


def coloured(latex, colour):
    return rf"\textcolor{{{colour}}}{{{latex}}}"


def _order(term):
    return [_order_atom(atom) for atom, _ in sorted(term, key=lambda f: _order_atom(f[0]))]


def _order_atom(atom):
    """Scalars such as α come first, then hats and letters, then the rest."""
    if isinstance(atom, tuple):
        return 3, str(sorted(map(str, atom)))
    greek = atom[0] == "\\" and not atom.startswith(("\\hat", "\\tilde", "\\bar", "\\theta"))
    return (0 if greek else 1), atom
