"""Find what each symbol in a paper means, with the sentence that says so.

Only fixed patterns are used, no language model. A meaning is always copied
from the paper, and a symbol without a clear definition gets none ("not sure").

To see the table of an arXiv paper: python -m src.symbols 1711.05101
"""
import re
from dataclasses import dataclass

from src.passages import all_passages

MAX_MEANINGS = 3
MAX_QUOTE_CHARS = 300

GREEK = dict(zip(
    "αβγδϵεζηθϑικλμµνξπρστυφϕχψωΓΔ∆ΘΛΞΠΣΦΨΩ",
    "alpha beta gamma delta epsilon epsilon zeta eta theta theta iota kappa lambda mu mu "
    "nu xi pi rho sigma tau upsilon phi phi chi psi omega Gamma Delta Delta Theta "
    "Lambda Xi Pi Sigma Phi Psi Omega".split(), strict=True,
))
GREEK_NAMES = "|".join(sorted({*GREEK.values(), "varepsilon", "vartheta", "varphi"}, key=len, reverse=True))

STYLE = re.compile(
    r"\\(?:bm|boldsymbol|pmb|math(?:bf|it|rm|sf|bb|cal|frak|scr)|text(?:it|bf|rm)"
    r"|displaystyle|bf|it|rm|left|right|big|Big)(?![a-zA-Z])\s*"
)
STYLED_SYMBOL = re.compile(STYLE.pattern + r"\{\s*(\\?[a-zA-Z]+)\s*\}")
MATH = re.compile(r"\$\$(.+?)\$\$|\$([^$]+)\$")
LATEX_SYMBOL = re.compile(
    r"(?:\\(?P<accent>hat|widehat|tilde|widetilde|bar|overline)\s*)?"
    rf"(?P<base>\\(?:{GREEK_NAMES})(?![a-zA-Z])|(?<![\\a-zA-Z])[a-zA-Z](?![a-zA-Z]))"
    r"(?P<marks>(?:\s*(?:'|[_^]\s*(?:\{[^{}]*\}|\\[a-zA-Z]+|\w)))*)"
)
# In PDF text the subscript follows directly: "β1", "mt", "vt−1".
PDF_SYMBOL = re.compile(
    # Not the letters of "w.r.t.", "y-axis", "it’s" or the operator "E[...]".
    rf"(?P<base>[{''.join(GREEK)}]|(?<![\w’'.])[a-zA-Z](?=[t\d]?(?![\w’'\[]|\.\w|-[a-z])))"
    r"(?P<sub>t?\d?(?![a-zA-Z\d]))(?:,\s?[ti]\b|[−-]1)?"
)
NOT_SYMBOLS = {"a", "A", "I", "at", "At", "it", "It"}
TIME = re.compile(r"\s*(?:[tkTnij]|0)?(?:\s*[=+\-−:].*)?\s*")

# Words that can end the name of a quantity: "learning rate", "moment vector".
HEADS = (
    "average|averages|bias|coefficient|constant|covariance|decay|dimension|estimate|"
    "factor|function|functions|gradient|gradients|learning rate|loss|LR|matrix|mean|moment|"
    "momentum|multiplier|norm|number|objective|optimizer|parameter|parameters|rate|rates|"
    "scale|schedule|size|step|stepsize|temperature|term|threshold|timestep|variance|"
    "vector|vectors|weights"
)
STOP = set(
    "a an the this that these those of with by for from in on at to into as is are was "
    "be and or but so then if when where while we our its their given let using use set "
    "initialize require input output each same both any all between over under per best "
    "require: input: initialize: than via no there exists therefore has have updates "
    "executes regularizing effectively call will met reduce incurs".split()
)
# Too vague on their own.
VAGUE = set(
    "average coefficient constant estimate factor function matrix mean number rate size "
    "step term vector".split()
)
ACTION = re.compile(r"^(?:initiali[sz]e|update|compute|get|set|calculate)s?\s+", re.I)


@dataclass(frozen=True)
class Mention:
    symbols: tuple  # what it is about; two for "β1, β2 ∈ [0, 1)"
    used: tuple  # every symbol in it
    start: int
    end: int
    alone: bool  # a symbol with at most its range or value, not a formula


def symbol_table(paper):
    """Return [{symbol, in_rule, definitions: [{meaning, quote, passage}]}].

    `definitions` has the best one first and is empty when none was found.
    """
    found, in_rule = {}, {}
    for passage in all_passages(paper):
        text = passage["display"]
        mentions = _mentions(text)
        rule = "\\leftarrow" in text or "\\gets" in text or "←" in text
        for mention in mentions:
            for symbol in mention.used:
                in_rule[symbol] = in_rule.get(symbol, False) or rule
        for rank, mention, meaning, span in _definitions(text, mentions):
            meaning = _tidy(meaning)
            words = re.sub(r"\$[^$]*\$", "", meaning)
            if not re.search(r"[a-zA-Z]{3}", words) or re.search(r"[*+=]", words):
                continue  # a formula or code
            for symbol in mention.symbols:
                entry = found.setdefault(symbol, {}).setdefault(meaning.lower(), {
                    "rank": rank, "count": 0, "order": len(found[symbol]),
                    "meaning": meaning, "quote": _quote(text, *span),
                    "passage": passage["id"],
                })
                entry["count"] += 1
                if rank < entry["rank"]:
                    entry.update(rank=rank, quote=_quote(text, *span), passage=passage["id"])

    # Single letters are too often plain text in a PDF to list them unexplained.
    pdf = not any("$" in p["display"] for p in all_passages(paper))
    table = []
    for symbol, rule in in_rule.items():
        options = sorted(
            found.get(symbol, {}).values(),
            key=lambda d: (d["rank"], -d["count"], d["order"]),
        )
        if options or rule and not (pdf and len(symbol) == 1):
            table.append({
                "symbol": symbol,
                "in_rule": rule,
                "definitions": [
                    {k: d[k] for k in ("meaning", "quote", "passage")}
                    for d in options[:MAX_MEANINGS]
                ],
            })
    return sorted(table, key=lambda row: not row["in_rule"])


def writes(paper, symbol):
    """Whether the letter of `symbol` is anywhere in the math, also as an index."""
    letter = re.search(r"\\?[a-zA-Z]+", re.sub(r"\\(?:hat|tilde|bar)\{", "", symbol))[0]
    if letter[0] == "\\":  # "\varepsilon" is the same letter as "\epsilon"
        token = re.compile(rf"\\(?:var)?{letter[1:]}(?![a-zA-Z])")
    else:
        token = re.compile(rf"(?<![\\a-zA-Z]){letter}(?![a-zA-Z])")
    for passage in all_passages(paper):
        text = passage["display"]
        if "$" in text:
            if any(token.search(STYLE.sub("", m[0])) for m in MATH.finditer(text)):
                return True
            continue
        for m in PDF_SYMBOL.finditer(text):
            base = "\\" + GREEK[m["base"]] if m["base"] in GREEK else m["base"]
            if letter == base or (letter == "t" and "t" in m["sub"]):
                return True
    return False


# Finding symbols

def latex_symbol(match):
    """One spelling per symbol: no fonts, no time index, "\\beta_1" for "β_{1,t}"."""
    base = re.sub(r"^\\var(?=epsilon|theta|phi)", r"\\", match["base"])
    marks, prime = match["marks"], ""
    if "'" in marks or "\\prime" in marks:
        prime = "'"
    subs = []
    for mark in re.findall(r"_\s*(\{[^{}]*\}|\\[a-zA-Z]+|\w)", marks):
        subs += [s.strip() for s in mark.strip("{}").split(",")]
    subs = [re.sub(r"^(\d)t$", r"\1", s) for s in subs if s and not TIME.fullmatch(s)]
    accent = {"widehat": "hat", "widetilde": "tilde", "overline": "bar"}.get(
        match["accent"], match["accent"]
    )
    name = f"\\{accent}{{{base}}}" if accent else base
    sub = ",".join(subs)
    return name + prime + (f"_{sub}" if len(sub) == 1 else f"_{{{sub}}}" if sub else "")


def time_index(match):
    """The time index of a symbol as (letter, shift): ("t", 0), ("t", -1), ("t", "-n")."""
    for mark in re.findall(r"_\s*(\{[^{}]*\}|\w)", match["marks"]):
        for sub in mark.strip("{}").split(","):
            found = re.fullmatch(r"\d?([tk])(?:([+-])(\w+))?", re.sub(r"\s", "", sub).replace("−", "-"))
            if found:
                letter, sign, by = found.groups()
                if by and not by.isdigit():
                    return letter, sign + by
                return letter, int(f"{sign}{by}") if by else 0
    return None


def pdf_symbol(match):
    base = match["base"]
    name = "\\" + GREEK[base] if base in GREEK else base
    digits = match["sub"].strip("t0")
    # A digit after a Latin letter is as often a power: "c2".
    return name + (f"_{digits}" if digits and base in GREEK else "")


def _mentions(text):
    if "$" in text:
        spans = MATH.finditer(text)
        return [m for m in (_latex_mention(s) for s in spans) if m]
    found = [
        m for m in PDF_SYMBOL.finditer(text)
        if m[0] not in NOT_SYMBOLS and not (m["base"] == "f" and text[m.end():m.end() + 1] == "f")
    ]
    out, i = [], 0
    while i < len(found):
        group = [found[i]]
        while i + 1 < len(found) and re.fullmatch(
            r",? and |, ", text[found[i].end():found[i + 1].start()]
        ):
            i += 1
            group.append(found[i])
        end = group[-1].end()
        # "β1, β2 ∈ [0, 1)" and "f (θ)" count as part of the mention.
        tail = re.compile(r"\s?∈ [\[(][^\])]*[\])]|\s?∈ \w+| \([α-ωϵ]\)").match(text, end)
        symbols = tuple(dict.fromkeys(map(pdf_symbol, group)))
        out.append(Mention(
            symbols, symbols, group[0].start(), tail.end() if tail else end, True,
        ))
        i += 1
    return out


def clean_math(raw):
    """Math without fonts and colours, and with single symbols out of their braces."""
    raw = re.sub(r"\\(?:text)?color\s*(?:\[\w+\]\s*)?\{[^{}]*\}", "", raw)
    raw = re.sub(r"\{\s*([+-])\s*\}", r"\1", raw)  # braces for tighter spacing
    # "\\lambda\\bm{x}" first: without its font, {x} would look like an argument.
    while (flat := STYLED_SYMBOL.sub(r" \1 ", raw)) != raw:
        raw = flat
    raw = STYLE.sub("", raw)
    while (flat := re.sub(r"(?<![_^a-zA-Z])\{\s*(\\?[a-zA-Z]+)\s*\}", r" \1 ", raw)) != raw:
        raw = flat
    raw = re.sub(r"(\\(?:hat|widehat|tilde|widetilde|bar|overline))\s*"
                 r"\{\s*(\\?[a-zA-Z]+)\s*((?:[_^]\s*(?:\{[^{}]*\}|\w)\s*)*)\}",
                 r"\1 \2\3 ", raw)
    return raw.strip()


def _latex_mention(span):
    raw = clean_math(span[1] or span[2])
    # Leave out words in formulas and the sets in "x \\in R^n".
    formula = re.sub(r"\\(?:text|operatorname)\s*\{[^}]*\}|\\in(?![a-zA-Z])[^,]*", " ", raw)
    used = tuple(dict.fromkeys(latex_symbol(m) for m in LATEX_SYMBOL.finditer(formula)))
    if not used:
        return None
    one = re.sub(r"\?P<\w+>", "", LATEX_SYMBOL.pattern)
    head = re.match(rf"\s*{one}(?:\s*\([^()]*\))?(?:\s*,\s*{one})*\s*", raw)
    alone = bool(head and re.fullmatch(
        r"(?:(?:\\in|\\leftarrow|\\gets|\\geq?|\\coloneqq)(?![a-zA-Z]).*|(?:=|:=|>).*)?",
        raw[head.end():], re.DOTALL,
    ))
    symbols = used
    if alone:
        inside = re.sub(r"\([^()]*\)", "", head[0])
        symbols = tuple(dict.fromkeys(latex_symbol(m) for m in LATEX_SYMBOL.finditer(inside)))
    return Mention(symbols, used, span.start(), span.end(), alone)


# Finding definitions, best evidence first

PHRASE = r"(?P<meaning>(?:[^.;:()$]|\$[^$]{1,20}\$){3,120}?)"
END = r"(?=\s*(?:[.;:,()]| that | which | when | where |Require|Input|Output|$| and (?:\$|[α-ωϵ])| for (?:all|any|each)))"
LISTED = re.compile(rf"\s?: {PHRASE}(?=\s*(?:[.;$]|Require|Input|Output|with parameters|\w+ ← |$))")
STATED = re.compile(
    r"\s?(?:(?:is|are|denotes?|represents?|indicates?|stands? for|be)"
    rf" (?:the|a|an|our)|,? the|= the) {PHRASE}{END}"
)
CONTROLS = re.compile(rf"\s?(?P<meaning>(?:defines?|controls?) the [^.;:()$]{{3,120}}?){END}")
COMMENT = re.compile(r"\s?←[^←]*?\((?P<meaning>[A-Z][a-z][^()]{4,90})\)")
SETTING = re.compile(r"[^.;]{0,80} (?:is|are) set to ")
RATE = re.compile(r"(?:decay|decays|grow|grows)(?: exponentially)? with $")


# "the second moments of the gradient $v_t$" is not about the gradient itself.
OF_GRADIENT = re.compile(
    r"\b((?:(?:first|second|1st|2nd)(?:[- ]order)? moments?|(?:moving )?averages?|variances?)"
    r" of (?:the )?(?:squared )?gradients?)\s*$", re.I,
)


def _definitions(text, mentions):
    """Yield (rank, mention, meaning, (start, end) of the evidence)."""
    for i, mention in enumerate(mentions):
        if not mention.alone:
            continue
        start, end = mention.start, mention.end
        before = text[max(0, start - 120):start]
        if m := LISTED.match(text, end):
            first = m["meaning"].lower().startswith("initial ")
            yield 4 if first else 0, mention, m["meaning"], (start, m.end())
        if m := CONTROLS.match(text, end):
            yield 1, mention, m["meaning"], (start, m.end())
        # "where S is the ..."; not "..., the ..." in the middle of a sentence.
        m = STATED.match(text, end)
        if m and (m[0].lstrip(" ,").startswith(("is", "are", "denote", "represent", "indicate",
                                               "stand", "be ", "=")) or before.endswith("where ")):
            if _names_quantity(m["meaning"]):
                yield 1, mention, m["meaning"], (start, m.end())
        if m := _comment(text, mention):
            yield 2, mention, ACTION.sub("", m["meaning"]), (start, m.end())
        # In pseudo-code, the words before "m0 ← 0" belong to the previous line.
        name = None if COMMENT.match(text, end) else _name_before(before)
        # "The parameters β1 and β2 are set to ..." does not say what they are.
        if name and re.fullmatch("parameters?", name, re.I) and SETTING.match(text, end):
            name = None
        if name:
            # The starting value describes a symbol less well than its general use.
            rank = 4 if name.lower().startswith("initial ") else 3
            yield rank, mention, name, (start - len(before) + before.rfind(name), end)
        if RATE.search(before) and i:
            subject = mentions[i - 1]
            if start - subject.end < 40:
                clause = text[subject.start:end]
                yield 5, mention, clause, (subject.start, end)


def _names_quantity(phrase):
    return re.search(rf"\b(?:{HEADS})\b", phrase, re.I)


def _comment(text, mention):
    """Pseudo-code comments: "m0 ← 0 (Initialize 1st moment vector)"."""
    m = COMMENT.match(text, mention.end)
    if not m or not ACTION.match(m["meaning"]) or len(mention.symbols) > 1:
        return None
    # "mt ← mt/(1 − βt1)": the PDF lost a hat, so this is not about m itself.
    own, value = text[mention.start:mention.end], text[mention.end:m.start("meaning")]
    return None if re.search(rf"(?<!\w){re.escape(own)}(?![\w−-])", value) else m


def _name_before(before):
    """The noun phrase right before a symbol: "momentum factor $\\beta_1$"."""
    if re.search(r"\$\s?: [^$]*$", before):
        return None  # "$\\theta$: resulting parameters $m$" is about theta
    parenthesis = before.endswith("(")
    words = before.rstrip("( ").split(" ") if parenthesis else before.rstrip().split(" ")
    if not parenthesis and not before.endswith(" "):
        return None
    if not re.fullmatch(HEADS, words[-1], re.I):
        return None
    if m := OF_GRADIENT.search(before):
        return m[1]
    name = []
    for word in reversed(words[-8:]):
        plain = word.lower()
        if parenthesis and name and plain in ("of", "the"):  # "averages of the gradient (mt)"
            name.insert(0, word)
            continue
        if plain in STOP or not re.fullmatch(r"(?:[\w/ﬁﬂ-]|\$_2\$)+", word):
            break
        name.insert(0, word)
    while name and name[0].lower() in STOP:
        name.pop(0)
    if len(name) == 1 and name[0].lower() in VAGUE:
        return None
    return " ".join(name) or None


def _tidy(meaning):
    meaning = meaning.replace("ﬁ", "fi").replace("ﬂ", "fl")
    meaning = re.sub(r"\s+", " ", meaning).strip(" ,")
    return re.sub(r"^(?:the|an?|our) ", "", meaning, flags=re.I)


def _quote(text, start, end):
    """The sentence around the evidence, copied as it is and cut at spaces."""
    left = max((m.end() for m in re.finditer(r"[.;]\s", text[:start])), default=0)
    stop = re.compile(r"[.;](?=\s|$)").search(text, end)
    right = stop.end() if stop else len(text)
    room = max(MAX_QUOTE_CHARS - (end - start), 0) // 2
    if start - left > room:
        left = _outside_math(text, text.find(" ", start - room) + 1, start)
    if right - end > room:
        right = text.rfind(" ", end, end + room)
        right = right if right > end else end
        while right > end and text.count("$", 0, right) % 2:
            right = max(text.rfind(" ", end, right), end)
    return text[left:right].strip()


def _outside_math(text, position, limit):
    while position < limit and text.count("$", 0, position) % 2:
        following = text.find(" ", position) + 1
        position = following if 0 < following < limit else limit
    return min(position, limit)


def load(link):
    """Read an arXiv paper for the command line: (metadata, paper)."""
    import sys

    from src import arxiv_client, parsing

    try:
        meta = arxiv_client.fetch_metadata(arxiv_client.parse_id(link))
        return meta, parsing.read_arxiv(meta)
    except (arxiv_client.ArxivError, parsing.ParseError) as e:
        sys.exit(f"{link}: {e}")


def main():
    import sys

    if len(sys.argv) != 2:
        sys.exit("Usage: python -m src.symbols <arXiv link or ID>")
    meta, paper = load(sys.argv[1])
    print(f"{meta.title} ({meta.id}, read from {paper['source_type']})\n")
    for row in symbol_table(paper):
        print(row["symbol"])
        for d in row["definitions"]:
            print(f"    {d['meaning']}\n        [P{d['passage']}] {d['quote']}")
        if not row["definitions"]:
            print("    not sure")


if __name__ == "__main__":
    main()
