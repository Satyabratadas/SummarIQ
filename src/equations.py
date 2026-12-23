"""Find what a symbol is from the update equations of an optimizer paper.

Many papers never say in words what m or β1 is, but write
m = β1 m + (1 − β1) g, which leaves no doubt. Only the fixed forms below are
used. The quote is the equation, copied from the paper; the meaning is our own
description of its form.
"""
import re

from src.passages import all_passages
from src.symbols import GREEK, LATEX_SYMBOL, MATH, clean_math, latex_symbol

# The equations of a baseline can stand next to those of the paper's own method.
OWN = re.compile(r"\(ours\)(?=.{0,60}?\b(?:given|input|require|initiali[sz]e))", re.I | re.S)
RATES = {"\\alpha", "\\eta", "\\gamma"}
RELATION = re.compile(r"(?<!_\{i)(?<!_\{j)(?<!_\{k)=|\\(?:leftarrow|gets|coloneqq|in)(?![a-zA-Z])")
STARTS = re.compile(r"[=+\-]|:=|\\(?:leftarrow|gets|coloneqq|in|cdot|times)(?![a-zA-Z])")
ENDS = re.compile(r"(?:=|\\leftarrow|\\gets|\\coloneqq)$")
BLOCK = re.compile(r"\\begin\{(aligned|gathered|split)\}(.*)\\end\{\1\}[.,;]?", re.S)
MAX_CHARS = 2000  # longer ones are proofs
PARAMETERS = {"\\theta", "\\Theta", "x", "X", "w", "W"}

# In these patterns <1> stands for symbol number 1 of the equation.
S = r"<(\d+)>"
LEFT = r"(?:^|(?<=[;}\])]))<(\d+)>="  # starts a line; not the i of "\sum_{i=1}"
END = r"(?![+\-*/^<(])"
AVERAGE = re.compile(rf"{LEFT}<(\d+)>{S}\+\(1-<\2>\)\(?{S}(\^2)?\)?{END}")
# Adan, and AdaX with "1+": the rate is the weight of the new value, not of the old average.
FLIPPED = re.compile(rf"{LEFT}\(1[+-]{S}\)<\1>\+<\2>(?:{S}(\^2)?{END}|(?=[<(]))")
# AdaBelief: how far the gradient is from its average.
VARIANCE = re.compile(
    rf"{LEFT}<(\d+)><\1>\+\(1-<\2>\)\{{?\({S}-{S}\)\^2\}}?(?:\+{S}\}}?)?{END}"
)
# Not a norm of it, and not a second derivative: ∇² or ∇(… ∇ …).
GRADIENT = re.compile(rf"{LEFT}(?![^=;]*(?:\\\||\|\||\\nabla(?:\^|[^=;]*\\nabla)))[^=;+\-]*\\nabla[^=;+\-]*(?=$|[;=])")
CORRECTED = re.compile(rf"{LEFT}(?:{S}/\(1-{S}\^t\)|\\frac\{{{S}\}}\{{1-{S}\^t\}}){END}")
LARGEST = re.compile(rf"{LEFT}\\max[({{\\]+{S},{S}")
UPDATE = re.compile(rf"{LEFT}[^=;]*?{S}-(?:(?:\\frac\{{)?{S})?")
DECAY = (re.compile(rf"{LEFT}[^=;]*\+{S}{S}"), re.compile(rf"{LEFT}\(1-{S}\){S}"))
SMALL = (re.compile(rf"\\sqrt\{{{S}\}}\+{S}"), re.compile(rf"{S}\+\\sqrt"))

# The way a PDF comes out: "mt ← β1 · mt−1 + (1 − β1) · gt", "g2t" for a square.
PDF_AVERAGE = re.compile(
    r"\b([a-z])t ?[←=] ?([α-ω]\d?) ?·? ?\1t−1 \+ \(1 − \2\) ?·? ?([a-z])(2)?t(?! ?[+−*/·])"
)
PDF_GRADIENT = re.compile(r"\b([a-z])t ?[←=] ?∇\S*")
PDF_SMALL = re.compile(r"√ ?[a-z]t \+ ϵ")  # "ˆϵ" is another constant in Adam

NEW_WEIGHT = "weight of the new value"
DECAYS = {"first moment": "first moment decay rate", "second moment": "second moment decay rate"}


def equation_roles(paper):
    """Return {symbol: (quantity, {meaning, quote, passage})}.

    A symbol that plays two different parts in the equations is left out.
    """
    found = {}

    def add(symbol, name, meaning, evidence):
        quote, passage = evidence
        found.setdefault(symbol, {}).setdefault(
            name, {"meaning": meaning, "quote": quote, "passage": passage}
        )

    # Lines rebuilt from a PDF come first: its text loses hats and roots.
    if rebuilt := paper.get("update_passages"):
        _latex_roles(rebuilt, add)
    passages = all_passages(paper)
    passages = own_passages(passages)
    if any("$" in p["display"] for p in passages):
        _latex_roles(passages, add)
    else:
        _pdf_roles(passages, add)
    return {
        symbol: next(iter(roles.items())) for symbol, roles in found.items() if len(roles) == 1
    }


def own_passages(passages):
    """Only the paper's own algorithm, where it is marked as such."""
    own = [(p, m.end()) for p in passages for m in OWN.finditer(p["display"])]
    return [{**p, "display": p["display"][start:]} for p, start in own] or passages


def _average(x, rate, old, gradient, squared, add, evidence):
    if x != old:
        # Lion mixes the two for its update without storing the result.
        add(x, "mixed gradient", f"mix of ${old}$ and the gradient ${gradient}$", evidence)
        add(rate, "mixing weight", f"weight of ${old}$ against the gradient ${gradient}$", evidence)
        return
    name = "second moment" if squared else "first moment"
    of = f"the squared gradient ${gradient}^2$" if squared else f"the gradient ${gradient}$"
    add(x, name, f"moving average of {of}", evidence)
    add(rate, DECAYS[name], f"decay rate of the moving average ${x}$", evidence)


def _latex_roles(passages, add):
    equations = [
        (*canonical(line), (m[0], p["id"]))
        for p in passages for m in MATH.finditer(p["display"]) if len(m[0]) <= MAX_CHARS
        for line in lines(m[1] or m[2])
    ]
    gradients, moments = set(), {}
    for text, symbols, evidence in equations:
        for m in GRADIENT.finditer(text):
            gradients.add(symbols[int(m[1])])
            add(symbols[int(m[1])], "gradient", "defined as a gradient ($\\nabla$)", evidence)
    for text, symbols, evidence in equations:
        for m in AVERAGE.finditer(text):
            x, rate, old, gradient = (symbols[int(i)] for i in m.groups()[:4])
            if gradient in gradients:
                _average(x, rate, old, gradient, m[5], add, evidence)
                if x == old:
                    moments[x] = "second moment" if m[5] else "first moment"
    for text, symbols, evidence in equations:
        for m in FLIPPED.finditer(text):
            x, rate = symbols[int(m[1])], symbols[int(m[2])]
            add(rate, NEW_WEIGHT, f"weight of the new value in the average ${x}$", evidence)
            if m[3] and symbols[int(m[3])] in gradients:
                moments[x] = "second moment" if m[4] else "first moment"
                add(x, moments[x], "moving average of the gradient" + " squared" * bool(m[4]), evidence)
        for m in VARIANCE.finditer(text):
            x, _, gradient, mean = (symbols[int(i)] for i in m.groups()[:4])
            if gradient in gradients and moments.get(mean) == "first moment":
                moments[x] = "gradient variance"
                add(x, moments[x], f"moving average of $({gradient} - {mean})^2$", evidence)
    for text, symbols, evidence in equations:
        def named(*groups, symbols=symbols):
            return [symbols[int(g)] for g in groups if g]

        for m in CORRECTED.finditer(text):
            x, old, _ = named(*m.groups())
            if old in moments and x != old:
                add(x, f"corrected {moments[old]}",
                    f"${old}$ corrected for its start at zero", evidence)
        for m in LARGEST.finditer(text):
            x, old, new = named(*m.groups())
            if x == old and new in moments:
                add(x, f"largest {moments[new]}", f"largest ${new}$ so far", evidence)
        for m in UPDATE.finditer(text):
            x, old, *rate = named(*m.groups())
            if x == old and x in PARAMETERS:
                add(x, "parameters", "what the update rule changes", evidence)
                # In "θ − η(α m)" the learning rate could be either of the two.
                after = re.match(rf"\(?{S}", text[m.end():])
                if rate and rate[0] in RATES and not (after and symbols[int(after[1])] in RATES):
                    add(rate[0], "learning rate", f"size of the step in the update of ${x}$", evidence)
        for pattern in DECAY:
            for m in pattern.finditer(text):
                x, rate, old = named(*m.groups())
                if x == old and x in PARAMETERS and rate.startswith("\\"):
                    add(rate, "weight decay", f"shrinks ${x}$ in its own update", evidence)
        for pattern in SMALL:
            for m in pattern.finditer(text):
                symbol = named(*m.groups())[-1]
                if symbol == "\\epsilon":
                    add(symbol, "denominator constant", "added to the square root", evidence)


def lines(latex):
    """The equations of a block such as "\\begin{aligned}a &= b \\\\ c &= d\\end{aligned}"."""
    block = BLOCK.fullmatch(latex.strip())
    if not block or "\\begin" in block[2]:
        return [latex]
    found = []
    for row in re.split(r"\\\\(?:\s*\[[^\]]*\])?", block[2]):
        new = True
        for cell in re.split(r"(?<!\\)&", row):
            cell = cell.strip()
            if not cell:
                continue
            # A line or a cell can go on with "= …" or "+ …".
            goes_on = STARTS.match(cell) or found and ENDS.search(found[-1]) and not new
            if found and goes_on:
                found[-1] += " " + cell
            else:
                found.append(cell)
            new = False
    # Only a list of assignments; anything else is one derivation.
    if len(found) > 1 and all(len(RELATION.findall(line)) == 1 for line in found):
        return found
    return [latex]


def canonical(raw, name=latex_symbol):
    """("<0>=<1><0>+(1-<1>)<2>", symbols), without spaces and layout.

    `name` gives the name of a symbol for its match.
    """
    text = re.sub(r"\\(?:text|operatorname|mathrm)\s*\{([^{}]*)\}",
                  lambda m: ";" if m[1].strip() in ("and", "") else f"\\{m[1].strip()}", raw)
    text = clean_math(text)
    text = re.sub(r"\\(?:quad|qquad)(?![a-zA-Z])|\\\\|\\ ", ";", text)
    text = re.sub(r"\\nabla\s*\\(?:cdot|times)(?![a-zA-Z])", r"\\divergence", text)
    text = re.sub(r"\\(?:cdot|odot|times|circ)(?![a-zA-Z])|\\[,;!]|&", "", text)
    text = re.sub(r"\\(?:leftarrow|gets|coloneqq)(?![a-zA-Z])|:=", "=", text)
    text = re.sub(r"~|\\mkern\s*-?[\d.]+mu|\\scriptstyle(?![a-zA-Z])", "", text)
    text = re.sub(r"\\nicefrac(?![a-zA-Z])", r"\\frac", text)
    text = re.sub(r"\\in\s*\\partial(?![a-zA-Z])", r"=\\nabla", text)  # any subgradient
    text = re.sub(r"(?<=[\w}])\s*\[\s*[ijl]\s*\]", "", text)  # "x[i]" is the part i of x
    symbols = []

    def number(match):
        symbol = name(match)
        if symbol not in symbols:
            symbols.append(symbol)
        power = re.search(r"\^\s*(?:\{([^{}]*)\}|(\\[a-zA-Z]+|\w))", match["marks"])
        power = (power[1] or power[2] or "").strip() if power else ""
        # "x^{(i)}" and "x^l" are the part of x in one layer.
        shown = f"^{power}" if power and not re.fullmatch(r"\(\w\)|l|\\ell", power) else ""
        if len(power) > 1 and shown:
            shown = f"^{{{power}}}"
        return f"<{symbols.index(symbol)}>{shown}"

    return re.sub(r"\s+", "", LATEX_SYMBOL.sub(number, text)), symbols


def _pdf_roles(passages, add):
    def name(text):
        if text[0] in GREEK:
            return "\\" + GREEK[text[0]] + (f"_{text[1:]}" if text[1:] else "")
        return text

    gradients = set()
    for p in passages:
        for m in PDF_GRADIENT.finditer(p["display"]):
            gradients.add(m[1])
            add(m[1], "gradient", "defined as a gradient (∇)", (m[0], p["id"]))
    for p in passages:
        for m in PDF_AVERAGE.finditer(p["display"]):
            if m[3] in gradients:
                _average(m[1], name(m[2]), m[1], m[3], m[4], add, (m[0], p["id"]))
        for m in PDF_SMALL.finditer(p["display"]):
            add("\\epsilon", "denominator constant", "added to the square root", (m[0], p["id"]))
