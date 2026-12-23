"""Match the symbols of two optimizer papers, with the sentences that prove it.

Every pair gets one of these answers:
  same      both papers define it, and the two meanings are the same quantity
  different both papers define this symbol, as two different quantities
  new       defined in the second paper; symbol and meaning are nowhere in the first
  gone      the other way round
  not sure  a definition is missing or unclear
A definition is a sentence, or an update equation of a known form. No language
model is used: two wordings are the same quantity only when both are in
QUANTITIES below.

To compare two arXiv papers: python -m src.matching 1412.6980 1711.05101
"""
import re

from src.equations import NEW_WEIGHT, PARAMETERS, equation_roles
from src.passages import all_passages
from src.symbols import load, symbol_table, writes

SAME, DIFFERENT, NEW, GONE, NOT_SURE = "same", "different", "new", "gone", "not sure"
ORDER = (DIFFERENT, NEW, GONE, SAME, NOT_SURE)

# The names optimizer papers use for each quantity. The first match counts.
QUANTITIES = [(name, re.compile(pattern, re.I)) for name, pattern in (
    ("decay of another symbol", r"\bdecays? exponentially with\b"),
    ("weight decay", r"weight decay|\bL[\W_]{0,3}2\W{0,3}(?:regulari[sz]ation|coefficient|penalty)"),
    ("schedule multiplier", r"schedule multiplier"),
    ("first moment decay rate",
     r"\bmomentum (?:factor|coefficient|parameter|constant)"
     r"|\b(?:first|1st)(?:[- ]order)? moment (?:factor|coefficient|parameter)\b"),
    ("second moment decay rate",
     r"\b(?:second|2nd)(?:[- ]order)? moment (?:factor|coefficient|parameter)\b"),
    ("moment decay rate", r"\bdecay rates?\b|\b(?:moving averages?|EMA) (?:parameter|coefficient|factor|rate)s?\b"),
    ("infinity norm", r"infinity norm"),
    ("second moment",
     r"\b(?:second|2nd)(?:[- ]order)?(?: raw)? moment"
     r"|moving averages? of (?:the )?squared gradients?"),
    ("first moment",
     r"\b(?:first|1st)(?:[- ]order)? moment|\bmomentum (?:vector|buffer)"
     r"|moving averages? of (?:the )?gradients?"),
    ("learning rate", r"\blearning rates?\b|\bLR\b|\bstep[- ]?sizes?\b|\bstep length"),
    ("time step", r"\btime[- ]?steps?\b"),
    ("gradient", r"\bgradients?\b"),
    ("objective", r"\bobjective\b|\bloss\b|\bcost function"),
    ("parameters", r"\bparameters?\b|\bweights\b"),
)]
PATTERNS = dict(QUANTITIES)
# Known only from equations; the words are for finding traces of them.
PATTERNS |= {name: re.compile(pattern, re.I) for name, pattern in (
    ("second moment decay rate", r"\bdecay rates?\b|\bmoment parameter\b"),
    ("corrected first moment", r"\bbias"),
    ("corrected second moment", r"\bbias"),
    ("largest first moment", r"\bmaximum of"),
    ("largest second moment", r"\bmaximum of"),
    ("gradient variance", r"\bgradient variance|\bvariance of (?:the )?gradients?"),
    ("corrected gradient variance", r"\bbias"),
    ("largest gradient variance", r"\bmaximum of"),
    ("denominator constant", r"\bdenominator|numerical stability"),
    (NEW_WEIGHT, r"\bmomentum|\bdecay rates?\b"),
    ("mixing weight", r"\binterpolat|\bmix"),
    ("mixed gradient", r"\binterpolat|\bmix"),
)}
EITHER_DECAY = "moment decay rate"  # does not say of which moment
DECAYS = {EITHER_DECAY, "first moment decay rate", "second moment decay rate"}
LONG_NAMES = 9  # these are looked for in the whole phrase
# These words turn a known quantity into another one: "squared gradient".
CHANGED = re.compile(
    r"\b(?:squared|adaptive|effective|ratio|corrected|variance|norm of|number of"
    r"|bound|difference|schedule(?! multiplier)|large)\b", re.I,
)
# "gradient of the loss" is about the gradient, not the loss.
DETAIL = re.compile(r"\s(?:of|w\.r\.t|with|for|on|at|in|made|that|when)\b", re.I)


def quantity(meaning):
    """The quantity a meaning names, or None when it is unknown or unclear."""
    text = re.sub(r"^(?:defines?|controls?) the (?:rate of the )?", "", meaning)
    if CHANGED.search(DETAIL.split(text)[0]):
        return None
    # Names such as "moving average of the gradient" include the detail.
    for name, pattern in QUANTITIES[:LONG_NAMES]:
        if m := pattern.search(text):
            head = DETAIL.search(text)
            if not head or m.start() < head.start():
                return name
    names = [name for name, p in QUANTITIES[LONG_NAMES:] if p.search(DETAIL.split(text)[0])]
    return names[0] if len(names) == 1 else None


def match_symbols(first, second, own=((), ()), rules=((), ())):
    """Return [{status, first, second, reason}] for two papers.

    `first` and `second` are {symbol, meaning, quote, passage}, or None when the
    symbol is not in that paper. An undefined symbol has the meaning None.
    `own` has the symbols of the update rule of each paper, which go before those
    of an algorithm that a paper only repeats, and `rules` has its equations as
    passages: what they say counts more than equations elsewhere in the paper.
    """
    a, b = _known(first, rules[0]), _known(second, rules[1])
    for known, symbols in zip((a, b), own, strict=True):
        for symbol in symbols:
            if symbol in known:
                known[symbol]["own"] = True
    rows, used_a, used_b = [], set(), set()

    def add(status, x, y, reason, *names):
        rows.append({
            "status": status,
            "first": _side(a, x, *names[:1]), "second": _side(b, y, *names[-1:]),
            "reason": reason,
        })
        used_a.add(x)
        used_b.add(y)

    # The same letter for the same quantity.
    for symbol in b:
        for name in b[symbol]["quantities"]:
            if symbol in _having(a, name) and symbol in _having(b, name):
                add(SAME, symbol, symbol, f"Both papers define it as the {name}.", name)
                break
    # Another letter, when only one symbol on each side is left for the quantity.
    for name in PATTERNS:
        xs, ys = _having(a, name), _having(b, name)
        if any(own) and not (set(xs) <= set(own[0]) and set(ys) <= set(own[1])):
            continue  # a symbol from another part of the paper
        if len(xs) == len(ys) == 1 and xs[0] not in used_a and ys[0] not in used_b:
            add(SAME, xs[0], ys[0], f"Both are the {name}, written differently.", name)
    # The same letter for something else. A letter that was matched above to
    # another one is reported here too, since that is easy to misread.
    for symbol in b:
        x, y = a.get(symbol), b[symbol]
        if x and x["clear"] and y["clear"] and _disjoint(x["quantities"], y["quantities"]):
            names = next(iter(x["quantities"])), next(iter(y["quantities"]))
            add(DIFFERENT, symbol, symbol,
                f"The {names[0]} in the first paper, the {names[1]} in the second.", *names)
    for symbol in b:
        if symbol not in used_b:
            twin = symbol if symbol in a and symbol not in used_a else None
            status, reason = _unmatched(b[symbol], symbol, twin and a[twin], first, "first")
            add(status, twin, symbol, reason)
    for symbol in a:
        if symbol not in used_a:
            status, reason = _unmatched(a[symbol], symbol, None, second, "second")
            add(GONE if status == NEW else status, symbol, None, reason)
    return sorted(rows, key=lambda row: ORDER.index(row["status"]))


def _disjoint(xs, ys):
    if EITHER_DECAY in {*xs, *ys} and DECAYS & set(xs) and DECAYS & set(ys):
        return False
    return not set(xs) & set(ys)


def _known(paper, rule=()):
    known = {}
    for row in symbol_table(paper):
        quantities = {}
        for definition in row["definitions"]:
            name = quantity(definition["meaning"])
            if name == "parameters" and row["symbol"] not in PARAMETERS:
                continue  # "the parameters β1 and β2" says nothing about them
            if name:
                quantities.setdefault(name, definition)
        definitions = row["definitions"]
        known[row["symbol"]] = {
            "in_rule": row["in_rule"],
            "definitions": definitions,
            "quantities": quantities,
            # "different" needs the best definition to be one we understand.
            "clear": bool(quantities and quantity(definitions[0]["meaning"])),
        }
    roles = equation_roles(paper)
    if rule:
        roles |= equation_roles({"passages": list(rule)})
    for symbol, (name, definition) in roles.items():
        row = known.setdefault(symbol, {"definitions": [], "quantities": {}})
        words = row["quantities"].setdefault(name, definition)
        # The text of an algorithm in a PDF is scrambled; its equations are rebuilt.
        if "←" in words["quote"] and "$" in definition["quote"]:
            row["quantities"][name] = definition
        if name in DECAYS:
            row["quantities"].pop(EITHER_DECAY, None)
        if name == NEW_WEIGHT:  # whatever the text calls it
            row["quantities"] = {name: definition}
        row["definitions"] = row["definitions"] or [definition]
        row["in_rule"] = row["clear"] = True
        row["role"] = name
    return known


def _having(known, name):
    """The symbols for a quantity; those of the update rule go before side remarks."""
    symbols = [symbol for symbol, row in known.items() if name in row["quantities"]]
    if name != "time step":  # the index of a sum is in the rule, but is not the time
        symbols = [symbol for symbol in symbols if known[symbol].get("own")] or symbols
    return (
        [symbol for symbol in symbols if known[symbol].get("role") == name]
        or [symbol for symbol in symbols if known[symbol]["in_rule"]] or symbols
    )


def _side(known, symbol, name=None):
    if symbol is None:
        return None
    row = known[symbol]
    best = row["quantities"].get(name) or next(iter(row["definitions"]), None)
    return {"symbol": symbol, **(best or {"meaning": None, "quote": None, "passage": None})}


def _unmatched(row, symbol, twin, other, which):
    """(status, reason) of a symbol without a partner in the `other` paper."""
    if not row["definitions"]:
        return NOT_SURE, "Nothing in the paper defines it."
    if twin:
        return NOT_SURE, (
            "The two meanings could not be compared." if twin["definitions"]
            else f"Nothing in the {which} paper defines it."
        )
    if not row["clear"]:
        return NOT_SURE, "Its meaning is not one of the known quantities."
    if writes(other, symbol):
        return NOT_SURE, f"The {which} paper uses it without a definition."
    text = " ".join(p["display"] for p in all_passages(other))
    if any(PATTERNS[name].search(text) for name in row["quantities"]):
        return NOT_SURE, f"The {which} paper mentions this quantity, but no symbol was matched."
    return NEW, f"Neither the symbol nor its meaning was found in the {which} paper."


def main():
    import sys

    if len(sys.argv) != 3:
        sys.exit("Usage: python -m src.matching <arXiv link or ID> <arXiv link or ID>")
    papers = [load(link) for link in sys.argv[1:]]
    for i, (meta, paper) in enumerate(papers, 1):
        print(f"{i}. {meta.title} ({meta.id}, read from {paper['source_type']})")
    for row in match_symbols(papers[0][1], papers[1][1]):
        symbols = [side["symbol"] for side in (row["first"], row["second"]) if side]
        print(f"\n{row['status'].upper()}  {' -> '.join(dict.fromkeys(symbols))}  {row['reason']}")
        for i, side in enumerate((row["first"], row["second"]), 1):
            if side and side["quote"]:
                print(f"    {i}. {side['meaning']}\n       [P{side['passage']}] {side['quote']}")


if __name__ == "__main__":
    main()
