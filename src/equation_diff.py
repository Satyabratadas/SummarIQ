"""Show how the update rule changed between two optimizer papers.

The second paper is written in the notation of the first, using only symbols
that `matching` proved to be the same. Each step is then compared term by term.

To compare two arXiv papers: python -m src.equation_diff 1412.6980 1711.05101
"""
import re

from src import algebra
from src.equations import (
    CORRECTED,
    GRADIENT,
    MAX_CHARS,
    PARAMETERS,
    canonical,
    equation_roles,
    lines,
    own_passages,
)
from src.matching import DIFFERENT, NOT_SURE, SAME, match_symbols
from src.number_check import check
from src.parsing import ParseError
from src.passages import all_passages
from src.symbols import (
    LATEX_SYMBOL,
    MATH,
    TIME,
    clean_math,
    latex_symbol,
    load,
    time_index,
)

CHANGED, ADDED, REMOVED = "changed", "added", "removed"
# A product over a set has no index: it is a projection, usually written \Pi.
PROJECTION = re.compile(r"\\prod(?=\s*_\s*\{?\s*\\mathcal)")
KNOWN_COMMANDS = {"\\nabla", "\\sum", "\\prod"} | {
    f"\\{name}" for name in "max min log ln exp sin cos tan tanh sup inf det Pi phi psi".split()
}
CAPTION = 60  # characters after an algorithm in which its caption starts
START_VALUE = re.compile(r"(?:\\[a-zA-Z]+|[a-zA-Z])\s*_\s*(?:0|\{\s*0\s*\})(?!\d)")
AVERAGED = re.compile(r"<(\d+)>=[^=]*<\1>\+")  # "m = … m + …"
# A step that cannot be read must not look as if the paper did not have it.
UNREAD = re.compile(r"<(\d+)>[^=<]*=()")
STEP = re.compile(r"<(\d+)>=(?!=)([^=;]+)")


class NoUpdateRule(ParseError):
    """A paper was read, but has no algorithm that can be compared."""


def diff(first, second):
    """Compare the update rules of two papers.

    Returns {steps, notation, symbols, check}, or None when one paper has no
    readable algorithm. `steps` is [{symbol, status, first, second, changes,
    unsure}]. A side is {latex, marked, original, quote, passage, section, page,
    skipped}, with `latex` in the common notation, `marked` with the changes in
    colour (None unless the step changed) and in `skipped` formulas next to it
    that are no step of their own. `changes` is [{change, latex, where}];
    `unsure` lists symbols taken as the same only because they are written the
    same. `notation` says how symbols of the second paper are written here,
    `symbols` has the evidence of `matching` for the symbols in the steps, and
    `check` is the result of `number_check`, for which the symbols in its
    `constant` were taken as fixed although one paper lets them change.
    """
    a, b = update_rule(first), update_rule(second)
    if not a or not b:
        return None
    in_rules = [{s for step in steps for s in step["symbols"]} for steps in (a, b)]
    rows = match_symbols(first, second, in_rules, (_as_passages(a), _as_passages(b)))
    rows = _match_parameters([_computed_or_given(row, a, b) for row in rows], a, b)
    hats = _clashing_hats(first, second, a, b)
    rows, alike = _match_by_equation(rows, a, b, hats)
    names, unsure = _common_names(rows, a, b, alike)
    names |= {hat: _primed(hat) for hat in hats}
    for older, symbol in (item for step in b for item in step["older"].items()):
        names[older] = older.replace(f"{{{symbol}}}", f"{{{names.get(symbol, symbol)}}}", 1)
        unsure.discard(older)
    a = [_rewrite(step, {}) for step in a]
    b = [_rewrite(step, names, hats) for step in b]

    steps, used = [], set()
    for x in a:
        y = next((y for y in b if y["symbol"] == x["symbol"] and id(y) not in used), None)
        if y:
            used.add(id(y))
        steps.append(_compare(x, y, unsure))
    # The steps that only the second paper has, each after the one before it.
    for i, y in enumerate(b):
        if id(y) not in used:
            before = b[i - 1] if i else None
            place = next((
                k + 1 for k, s in enumerate(steps) if before and s["second"] is before
            ), 0 if not i else len(steps))
            steps.insert(place, _compare(None, y, unsure))
    shown = {s for step in b for s in step["symbols"]}
    for step in b:
        if step.get("corrects"):
            names[f"corrected {step['corrects']}"] = step["symbol"]
            shown.add(step["symbol"])
    _doubt_missing(steps)
    varying = _compare_indices(steps, a, b, unsure)
    places = [
        {p["id"]: {"section": p["section_name"], "page": p["page"]} for p in all_passages(paper)}
        for paper in (first, second)
    ]
    return {
        "steps": [_public(step, places) for step in steps],
        "symbols": [
            _with_places(row, places) for row in rows
            if any(
                row[k] and row[k]["symbol"] in used
                for k, used in zip(("first", "second"), in_rules, strict=True)
            )
        ],
        "notation": [
            {"symbol": old, "shown": new} for old, new in names.items() if old != new and new in shown
        ],
        "check": {**check(a, b, unsure), "constant": varying},
    }


def compare_papers(first, second):
    """`diff`, with a message for the reader when it is not possible."""
    refused = [
        f"“{paper['title']}” cannot be compared step by step. {why_unread(paper)}"
        for paper in (first, second) if not update_rule(paper)
    ]
    if refused:
        raise NoUpdateRule("\n\n".join(refused))
    return diff(first, second)


def why_unread(paper):
    """Tell the reader why `update_rule` found nothing in a paper."""
    blocks = _blocks(own_passages(paper.get("update_passages") or all_passages(paper)))
    complete = [b for b in blocks if len(b) > 1 and _has_update(b)]
    if any(not _is_cited(b) for b in complete):
        return "It shows several algorithms, and it is not clear which one is its own."
    if complete:
        return "The algorithms that were found in it are cited from other papers."
    if blocks:
        return (
            "It has an equation for the gradient, but no equation after it was recognized as "
            "the update of the parameters. The paper may describe that step in words."
        )
    return (
        "No equation for the gradient was found, such as g = ∇f(θ). The paper may not be about "
        "an optimizer, or it may write this step in words or in another way."
    )


def update_rule(paper):
    """The steps of the paper's main algorithm, from the gradient on."""
    every = paper.get("update_passages") or all_passages(paper)
    own = own_passages(every)
    # Appendices hold variants of the algorithm; look there last.
    main = [] if own is not every else paper.get("update_passages") or paper["passages"]
    names = _title_names(paper.get("title") or "")
    return _main_block(main, names) or _main_block(own, names)


def _compare_indices(steps, a, b, unsure):
    """Add where a given symbol is fixed in one paper and has a time index in the other.

    Returns these symbols with their index, such as "\\alpha_{t}".
    """
    computed = {step["symbol"] for step in a + b} | unsure | {"t", "T", "f"}
    varying = [set().union(*(step["varying"] for step in rule)) - computed for rule in (a, b)]
    found = {}
    for step in steps:
        x, y = step["first"], step["second"]
        if not x or not y or x["gradient"] or y["gradient"] or step["status"] == NOT_SURE:
            continue
        for symbol in sorted((varying[0] ^ varying[1]) & set(x["symbols"]) & set(y["symbols"])):
            if symbol in found:
                continue
            found[symbol] = _with_index(symbol)
            added = symbol in varying[1]
            step["changes"].append({
                "change": "index added" if added else "index removed",
                "latex": found[symbol] if added else symbol,
                "where": symbol if added else found[symbol],
            })
            if step["status"] == SAME:
                step["status"] = CHANGED
    return list(found.values())


def _with_index(symbol):
    if symbol[0] == "{":
        return f"{symbol}_{{t}}"
    base, _, own = symbol.partition("_")
    return f"{base}_{{{own.strip('{}')},t}}" if own else f"{base}_{{t}}"


def _doubt_missing(steps):
    """What one paper seems to lack can be in a step of it that was not read."""
    for side, other in (("first", "second"), ("second", "first")):
        if any(s[side] and not s[other] and not s[side]["right"] for s in steps):
            for step in steps:
                if not step[side] or not step[other]:
                    step["status"] = NOT_SURE


def _as_passages(steps):
    return [{"id": step["passage"], "display": step["quote"]} for step in steps]


def _match_parameters(rows, a, b):
    """What both rules update from its last value are the parameters, whatever the text says."""
    updated = [
        {s["symbol"]: s for s in steps if s["right"] and _updates_parameters(s)} for steps in (a, b)
    ]
    if len(updated[0]) != 1 or len(updated[1]) != 1:
        return rows
    (x, first), (y, second) = (next(iter(u.items())) for u in updated)
    if any(r["status"] == SAME and (r["first"]["symbol"] == x or r["second"]["symbol"] == y) for r in rows):
        return rows
    rows = [r for r in rows if r["status"] != DIFFERENT or not x == y == r["first"]["symbol"]]
    return _with_match(rows, x, y, first, second, "Both papers update it from its last value.")


def _computed_or_given(row, a, b):
    """What one paper computes in its rule is not what the other takes as given.

    The η of AdaBound stands where Adam has α, but is α divided by √v and clipped.
    """
    if row["status"] != SAME:
        return row
    computed = [
        row[side]["symbol"] in {step["symbol"] for step in rule}
        for side, rule in (("first", a), ("second", b))
    ]
    used = [
        any(row[side]["symbol"] in step["symbols"] for step in rule)
        for side, rule in (("first", a), ("second", b))
    ]
    if not all(used) or computed[0] == computed[1]:
        return row
    which = ("first", "second") if computed[0] else ("second", "first")
    return {**row, "status": DIFFERENT, "reason": (
        f"The {which[0]} paper computes it in every step, the {which[1]} takes it as given."
    )}


def _title_names(title):
    """Words of a title that can name a method: "Adam: …", "The AdaBelief Optimizer"."""
    before, colon, _ = title.partition(":")
    names = set(re.findall(r"\w+[A-Z]\w*", title))
    if colon and len(before.split()) <= 3:
        names |= set(re.findall(r"\w{3,}", before))
    return names


def _blocks(passages):
    """Runs of steps that each start at a gradient."""
    blocks, last = [], None
    for index, passage in enumerate(passages):
        for match in MATH.finditer(passage["display"]):
            if len(match[0]) > MAX_CHARS:
                continue
            for written in lines(match[1] or match[2]):
                latex = PROJECTION.sub(r"\\Pi", written)
                text, symbols = canonical(latex)
                step = STEP.fullmatch(text.rstrip(".,;")) or UNREAD.match(text)
                if text[:1] in "+-" and blocks and blocks[-1] and blocks[-1][-1]["index"] == index:
                    blocks[-1][-1]["skipped"].append(match[0])
                if not step:
                    continue
                step = {
                    "symbol": symbols[int(step[1])], "right": step[2] or "", "symbols": symbols,
                    "text": text, "gradient": bool(GRADIENT.search(text)),
                    "latex": latex, "written": written, "quote": match[0], "passage": passage["id"],
                    "index": index, "skipped": [],
                    "after": passage["display"][match.end():match.end() + CAPTION].split("$")[0],
                }
                if step["gradient"]:
                    # Schedule-Free: "y = (1 − β)z + βx" comes before "g = ∇f(y)".
                    at = set(step["symbols"]) - {step["symbol"]}
                    before = last if last and last["index"] == index and last["symbol"] in at else None
                    if before and (last["gradient"] or not last["right"] or _updates_itself(last)):
                        before = None  # the end of the algorithm above
                    blocks.append([before] if before else [])
                    # "Shampoo [citation] introduces …": not the paper's own.
                    if "[citation]" in passage["display"][:match.start()]:
                        blocks[-1].append({**step, "cited": True})
                        last = step
                        continue
                last = step
                if blocks and _continues(blocks[-1], step):
                    blocks[-1].append(step)
    return blocks


def _is_cited(block):
    return any(step.get("cited") for step in block)


def _main_block(passages, names):
    best = _own_block([
        b for b in _blocks(passages) if len(b) > 1 and _has_update(b) and not _is_cited(b)
    ], names)
    if not best:
        return None
    # LAMB writes the corrected value over the old one, "m = m/(1 − β^t)". From
    # there on, its m is what other papers call m̂.
    hats = {}
    for step in best:
        step["hats"] = dict(hats)
        if CORRECTED.search(step["text"]) and _updates_itself(step):
            hats[step["symbol"]] = f"\\hat{{{step['symbol']}}}"
            step["corrects"] = step["symbol"]
    # Text can show an older average before the one it proposes. Which of the two
    # counts is then unknown.
    averages = [
        step["symbol"] for step in best if step["symbol"] not in PARAMETERS
        and AVERAGED.match(step["text"])
    ]
    for step in best:
        step["unclear"] = averages.count(step["symbol"]) > 1
    _read_time_indices(best)
    return best


def _read_time_indices(steps):
    """Tell g_{t-n} from g_t, and note which given symbols can change every step.

    Usually an index says nothing new: an average is made from its last value,
    and papers count from θ_t to θ_{t+1} or from θ_{t-1} to θ_t.
    """
    defined = {}
    for step in steps:
        left = LATEX_SYMBOL.search(clean_math(step["latex"]))
        defined.setdefault(step["symbol"], time_index(left) if left else None)
    for step in steps:
        step["varying"], step["older"], step["early"] = set(), {}, set()
        if step["gradient"]:
            continue
        ages = {}
        for match in LATEX_SYMBOL.finditer(clean_math(step["latex"])):
            symbol, index = latex_symbol(match), time_index(match)
            if index and symbol not in defined:
                step["varying"].add(symbol)
            elif index and defined[symbol] and index[0] == defined[symbol][0]:
                ages.setdefault(symbol, {})[index] = _age(defined[symbol][1], index[1])

        def name(match, ages=ages, step=step):
            symbol, index = latex_symbol(match), time_index(match)
            if symbol in defined and START_VALUE.fullmatch(match[0].strip()):
                older = f"{{{symbol}}}_{{0}}"  # MADGRAD goes on from x_0, not from x
                step["older"][older] = symbol
                return older
            found = ages.get(symbol, {})
            age = found.get(index, 0)
            # In "g_t − g_{t-1}" the two are not the same.
            both = age == 1 and symbol != step["symbol"] and 0 in found.values()
            if age in (0, 1) and not both:
                return symbol
            older = f"{{{symbol}}}_{{{index[0]}{index[1]}}}"
            step["older"][older] = symbol
            return older

        # "m_t = … g'_t" with g'_t computed only further down.
        done = {s["symbol"] for s in steps[:steps.index(step) + 1]}
        step["early"] = {s for s, found in ages.items() if 0 in found.values()} - done
        text, symbols = canonical(step["latex"], name)
        if step["older"] and (read := STEP.fullmatch(text.rstrip(".,;"))):
            step |= {"right": read[2], "symbols": symbols, "text": text}


def _age(defined, used):
    """How many steps old a value is, or its shift when that is a letter."""
    if isinstance(defined, int) and isinstance(used, int):
        return max(defined - used, 0)
    return 0 if defined == used else used


def _own_block(blocks, names):
    """The paper's own algorithm, or None when that is not clear."""
    # The algorithm of a baseline can stand next to it, so the captions decide:
    # "Adam Optimizer", "AdaBelief Optimizer".
    captions = [names & set(re.findall(r"\w+", b[-1]["after"])) for b in blocks]
    shared = set.intersection(*captions) if captions else set()
    blocks = [b for b, c in zip(blocks, captions, strict=True) if c - shared] or blocks
    # Then it is the one that computes most things from the gradient.
    sizes = [len({s["symbol"] for s in b}) for b in blocks]
    largest = [b for b, size in zip(blocks, sizes, strict=True) if size == max(sizes)]
    if len({tuple((s["symbol"], s["right"]) for s in b) for b in largest}) > 1:
        return None
    return largest[0] if largest else None


def _continues(block, step):
    if step["symbol"] == "t" or re.fullmatch(r"[\d.^{}\-e]+", step["right"]):
        return False  # "t = t + 1", starting values and constants such as 10^{-8}
    if not block:
        return True
    if step["index"] == block[-1]["index"]:
        return True
    # An algorithm can go on in the next passage until the parameters change.
    done = _has_update(block)
    return step["index"] == block[-1]["index"] + 1 and not done


def _updates_itself(step):
    return _uses(step["symbol"], step["right"], step["symbols"])


def _uses(symbol, right, symbols):
    return symbol in [symbols[int(n)] for n in re.findall(r"<(\d+)>", right)]


def _has_update(block):
    """Whether the block updates what its gradient is taken at, "θ" in "∇f(θ)"."""
    at = {s for step in block if step["gradient"] for s in step["symbols"]} & PARAMETERS
    parameters = at or PARAMETERS
    if any(step["symbol"] in parameters and _updates_parameters(step) for step in block):
        return True
    # NosAdam: "x̂ = x − α m/√V" and then "x = P(x̂)".
    between = {
        step["symbol"] for step in block
        if step["right"] and any(_updates_from_last(step, x) for x in parameters)
    }
    return any(
        step["symbol"] in parameters
        and any(_updates_from_last(step, s) for s in between if s == _with_hat(step["symbol"]))
        for step in block
    )


def _updates_parameters(step):
    if step["symbol"] not in PARAMETERS:
        return False
    return not step["right"] or _updates_from_last(step, step["symbol"])


def _updates_from_last(step, symbol):
    """Whether a step uses `symbol`, and not only its first value."""
    # "θ = u + θ_0" starts from the first value; it does not update the last one.
    text, symbols = canonical(START_VALUE.sub(r"\\start ", step["latex"]))
    match = STEP.fullmatch(text.rstrip(".,;"))
    return bool(match) and _uses(symbol, match[2], symbols)


def _match_by_equation(rows, a, b, hats):
    """Match symbols that no text explains, but that both papers compute the same way.

    Returns the rows and the symbols whose equations are the same only if another
    symbol, which nothing proves, is the same too.
    """
    alike = set()
    first = _by_symbol([_rewrite(step, {}) for step in a], a)
    second = _by_symbol(b, b)
    while True:
        matched = [{r[k]["symbol"] for r in rows if r["status"] == SAME} for k in ("first", "second")]
        different = {
            (r["first"]["symbol"], r["second"]["symbol"]) for r in rows if r["status"] == DIFFERENT
        }
        names, unsure = _common_names(rows, a, b, alike)
        names |= {hat: _primed(hat) for hat in hats}
        sure, open_ = [], []
        for y, steps in second.items():
            if y in matched[1] | alike:
                continue
            for x, others in first.items():
                if x in matched[0] | alike or (x, y) in different or len(steps) != len(others):
                    continue
                mine = [_rewrite(step, {**names, y: x}, hats) for step in steps]
                if any(_content(p) != _content(q) for p, q in zip(others, mine, strict=True)):
                    continue
                if not unsure & {s for step in mine for s in step["symbols"]} - {x}:
                    sure.append((x, y))
                elif x == y:
                    open_.append(x)
        # One of a kind on both sides, or else the same letter.
        pairs = [
            (x, y) for x, y in sure
            if x == y or sum(x == p for p, _ in sure) == sum(y == q for _, q in sure) == 1
        ]
        if pairs:
            x, y = pairs[0]
            rows = _with_match(rows, x, y, first[x][0], second[y][0])
        elif open_:
            alike.add(open_[0])
        else:
            break
    # Symbols that are computed from each other, as d and B in Apollo, can only be
    # matched together: with the same equations, they stay the same in every step.
    group = {
        s for s in first.keys() & second.keys()
        if s not in matched[0] | matched[1] | alike and (s, s) not in different
    }
    while group:
        names, unsure = _common_names(rows, a, b, alike | group)
        names |= {hat: _primed(hat) for hat in hats}
        mine = {s: [_rewrite(step, names, hats) for step in second[s]] for s in group}
        same = {s for s in group if [*map(_content, first[s])] == [*map(_content, mine[s])]}
        if same == group:
            used = {s for steps in mine.values() for step in steps for s in step["symbols"]}
            if unsure & used - group:
                return rows, alike | group
            for s in sorted(group):
                rows = _with_match(rows, s, s, first[s][0], second[s][0])
            break
        group = same
    return rows, alike


def _by_symbol(steps, written):
    """{symbol as the paper writes it: its steps}, without the gradient."""
    found = {}
    for step, source in zip(steps, written, strict=True):
        if not step["gradient"]:
            found.setdefault(source["symbol"], []).append(step)
    return found


def _content(step):
    if step["value"] is not None:
        return step["value"]
    return re.sub(r"<(\d+)>", lambda m: step["symbols"][int(m[1])], step["text"])


def _with_match(rows, x, y, first, second, reason="Both papers compute it with the same equation."):
    """The rows with x and y as the same symbol, on the evidence of their equations."""
    kept = []
    for row in rows:
        sides = {
            k: row[k] if row[k] and row[k]["symbol"] != symbol else None
            for k, symbol in (("first", x), ("second", y))
        }
        if row["status"] in (SAME, DIFFERENT):
            kept.append(row)
        elif sides["first"] or sides["second"]:
            kept.append({**row, **sides})
    meaning = "computed in the update rule"
    last = max((i for i, row in enumerate(kept) if row["status"] == SAME), default=-1)
    kept.insert(last + 1, {
        "status": SAME, "reason": reason,
        "first": {"symbol": x, "meaning": meaning, "quote": first["quote"], "passage": first["passage"]},
        "second": {"symbol": y, "meaning": meaning, "quote": second["quote"], "passage": second["passage"]},
    })
    return kept


def _common_names(rows, a, b, alike=()):
    """({symbol of the second paper: name in the first}, unsure symbols).

    `alike` are symbols of both papers to take as the same, but not for sure.
    """
    names = {
        row["second"]["symbol"]: row["first"]["symbol"] for row in rows if row["status"] == SAME
    }
    different = {row["second"]["symbol"] for row in rows if row["status"] == DIFFERENT}
    taken = {s for step in a for s in step["symbols"]} | set(names.values())
    computed = {step["symbol"] for step in a} & {step["symbol"] for step in b}
    names |= {symbol: symbol for symbol in alike}
    unsure = set(alike)
    for symbol in dict.fromkeys(s for step in b for s in step["symbols"]):
        if symbol in names or symbol in ("t", "T", "f"):
            continue
        if symbol not in taken:
            names[symbol] = symbol
        elif symbol not in different | computed | set(names.values()):
            names[symbol] = symbol
            unsure.add(symbol)
        else:  # the letter stands for something else in the first paper
            names[symbol] = _primed(symbol)
    return names, unsure


def _primed(symbol):
    return f"{{{symbol}'}}"


def _clashing_hats(first, second, a, b):
    """Hats given to a corrected value that mean something else in the other paper."""
    given, corrected = [], []
    for paper, steps in ((first, a), (second, b)):
        given.append({_with_hat(s["corrects"]) for s in steps if s.get("corrects")})
        corrected.append(given[-1] | {
            symbol for symbol, (name, _) in equation_roles(paper).items()
            if name.startswith("corrected")
        })
    used = [{s for step in steps for s in step["symbols"]} for steps in (a, b)]
    return {
        hat for hat in given[0] | given[1]
        if hat in given[0] | used[0] and hat in given[1] | used[1]
        and not (hat in corrected[0] and hat in corrected[1])
    }


def _rewrite(step, names, clashing=()):
    def hat(symbol):
        shown = _with_hat(symbol)
        return _primed(shown) if shown in clashing else shown

    names = {**names, **{s: hat(names.get(s, s)) for s in step["hats"]}}
    symbols = [names.get(s, s) for s in step["symbols"]]
    varying = {names.get(s, s) for s in step["varying"]}
    try:
        if step["unclear"]:
            raise algebra.Unreadable("two averages")
        _check_commands(step)
        value = algebra.parse(step["right"], symbols)
    except algebra.Unreadable:
        value = None
    symbol, latex = names.get(step["symbol"], step["symbol"]), _renamed(step["latex"], names)
    if step.get("corrects"):
        left, sign, right = re.split(r"(=|\\leftarrow|\\gets)", latex, maxsplit=1)
        latex = _renamed(left, {symbol: hat(symbol)}) + sign + right
        symbol = hat(symbol)
    return {
        **step, "symbol": symbol, "symbols": symbols, "varying": varying,
        "early": {names.get(s, s) for s in step["early"]},
        "value": value, "original": step["written"], "latex": latex,
    }


def _check_commands(step):
    """A command that is not known to be a function may be anything, even layout."""
    called = re.findall(r"\\[a-zA-Z]+(?=[(_]|\\\{)", step["right"])
    for name in set(called) - KNOWN_COMMANDS:
        # Not so for "\\text{sign}(x)", which is written as a name.
        if re.search(re.escape(name) + r"(?![a-zA-Z])", step["written"]):
            raise algebra.Unreadable(name)


def _with_hat(symbol):
    return f"\\hat{{{symbol}}}"


def _renamed(latex, names):
    """The equation as the paper writes it, with other names for its symbols."""
    def replace(match):
        symbol = latex_symbol(match)
        name = names.get(symbol, symbol)
        if name == symbol and match["marks"].count("_") < 2:  # "β_2 _t" is not valid
            return match[0]
        # Keep what latex_symbol left out: time indices and powers.
        subs = [
            s for mark in re.findall(r"_\s*(\{[^{}]*\}|\\[a-zA-Z]+|\w)", match["marks"])
            for s in mark.strip("{}").split(",") if TIME.fullmatch(s)
        ]
        ups = re.findall(r"\^\s*(\{[^{}]*\}|\\[a-zA-Z]+|\w)", match["marks"])
        base, _, own = (name, "", "") if name[0] == "{" else name.partition("_")
        subs = [own.strip("{}")] * bool(own) + subs
        return (
            f" {base}" + (f"_{{{','.join(subs)}}}" if subs else "") + "".join(f"^{u}" for u in ups) + " "
        )

    if all(old == new for old, new in names.items()):
        return latex
    return LATEX_SYMBOL.sub(replace, clean_math(latex)).strip()


def _compare(x, y, unsure):
    result = {"first": x, "second": y, "changes": [], "unsure": []}
    if (x or y)["unclear"]:
        return {**result, "status": NOT_SURE}
    if not x or not y:
        return {**result, "status": REMOVED if x else ADDED}
    doubts = unsure & set(x["symbols"]) & set(y["symbols"])
    # What is computed here is in doubt only because of the other symbols.
    result["unsure"] = sorted(doubts - {x["symbol"]} or doubts)
    if x["gradient"] and y["gradient"]:
        return {**result, "status": SAME}  # of whatever each paper minimizes
    if x["value"] is None or y["value"] is None:
        return {**result, "status": NOT_SURE}
    if x["value"] == y["value"]:
        return {**result, "status": NOT_SURE if result["unsure"] else SAME}
    values, changes, outer = [x["value"], y["value"]], [], ["{}", "{}"]
    for i, change in enumerate(("removed", "added")):
        # AMSGrad: the whole update is inside a projection Π(...).
        inner = algebra.single_function(values[i])
        if inner and not algebra.single_function(values[1 - i]):
            values[i] = inner[1]
            changes.append((f"function {change}", algebra.function_latex(inner[0]), None))
            outer[i] = algebra.coloured(
                algebra.function_latex(inner[0]), (algebra.REMOVED, algebra.ADDED)[i]
            ) + r"\left({}\right)"
    changes += algebra.compare(*values)
    for side, text, wrap in zip((x, y), algebra.marked(*values), outer, strict=True):
        side["marked"] = rf"{side['symbol']} \leftarrow " + wrap.replace("{}", text)
    return {**result, "status": CHANGED, "changes": [
        {"change": change, "latex": latex, "where": where} for change, latex, where in changes
    ]}


def _public(step, places):
    keep = ("latex", "marked", "original", "quote", "passage", "skipped")
    symbol = (step["first"] or step["second"])["symbol"]
    sides = {k: step[k] and {key: step[k].get(key) for key in keep} for k in ("first", "second")}
    return _with_places({"symbol": symbol, **step, **sides}, places)


def _with_places(row, places):
    """Say where the passage of each side is, for a reader who has the paper."""
    return row | {
        k: row[k] and {**row[k], **place.get(row[k]["passage"], {"section": None, "page": None})}
        for k, place in zip(("first", "second"), places, strict=True)
    }


def main():
    import sys

    if len(sys.argv) != 3:
        sys.exit("Usage: python -m src.equation_diff <arXiv link or ID> <arXiv link or ID>")
    papers = [load(link) for link in sys.argv[1:]]
    for i, (meta, paper) in enumerate(papers, 1):
        print(f"{i}. {meta.title} ({meta.id}, read from {paper['source_type']})")
    result = diff(papers[0][1], papers[1][1])
    if not result:
        sys.exit("No update rule could be read in one of the papers.")
    print_diff(result)


def print_diff(result):
    for row in result["notation"]:
        print(f"{row['symbol']} of paper 2 is written {row['shown']}")
    for step in result["steps"]:
        print(f"\n{step['status'].upper()}")
        for i, side in enumerate((step["first"], step["second"]), 1):
            if side:
                print(f"    {i}. [P{side['passage']}] {side['latex']}")
                for formula in side["skipped"]:
                    print(f"       Left out, not a full equation: {formula}")
        for c in step["changes"]:
            place = "instead of" if c["change"].startswith("index") else "in"
            print(f"    -> {c['change']}: {c['latex']}" + (f"   {place} {c['where']}" if c["where"] else ""))
        if step["unsure"]:
            print(f"    Not proven to be the same: {', '.join(step['unsure'])}")
    found = result["check"]
    settings = " and ".join(f"{symbol} = {value}" for symbol, value in found["settings"].items())
    if found["status"].startswith("equal"):
        for symbol in found["assumed"]:
            print(f"\nWITH NUMBERS, if {symbol} means the same in both papers:")
        if found["projection"]:
            print("\nWITH NUMBERS, where the projection changes nothing:")
    if found["constant"] and found["status"].startswith("equal"):
        print(f"\nWITH NUMBERS, for a constant {' and '.join(found['constant'])}:")
    print("\nWITH NUMBERS: " + {
        "equal": "both rules give the same results.",
        "equal when": f"both rules give the same results when {settings}.",
        "different": "the results differ, also with simple values for the symbols only one rule has.",
        "not computed": f"not computed. {found['detail']}",
    }[found["status"]])


if __name__ == "__main__":
    main()
