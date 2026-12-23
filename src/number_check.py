"""Run two update rules on the same gradients and see when they agree.

The equations are used as they were read from the papers, so this also tests the
reading: a lost term or a wrong match shows up as different numbers. Nothing is
assumed about a function that a paper leaves open, such as φ in LAMB.
"""
import math
import random
import re
from itertools import combinations, product

SIZE = 3  # numbers in the parameter vector
STEPS = 10
TRIALS = 3
MAX_EXTRA = 5
TOLERANCE = 1e-9
FUNCTIONS = {
    "\\max": max, "\\min": min,
    "\\sign": lambda x: (x > 0) - (x < 0),
    "\\diag": lambda x: x,  # every operation here is on single elements
    "\\exp": math.exp, "\\log": math.log,
}


class NotComputable(ValueError):
    pass


def check(first, second, unsure=()):
    """Compare two rewritten update rules, see `equation_diff`.

    Returns {status, settings, detail}. The status is "equal" (always), "equal
    when" (with `settings`, such as {"\\lambda": 0}), "different" (also with 0
    or 1 for every symbol that only one rule has) or "not computed".
    """
    try:
        rules = [_Rule(first), _Rule(second)]
        if rules[0].parameters != rules[1].parameters:
            raise NotComputable("The two rules do not update the same symbol.")
        older = [s for rule in rules for s in rule.settings if re.search(r"_\{[tk][+-]", s)]
        if older:
            raise NotComputable(f"It uses an older value, {older[0]}.")
        shared = set(unsure) & rules[0].settings & rules[1].settings
        if shared:
            raise NotComputable(f"Not proven to be the same: {', '.join(sorted(shared))}.")
        extra = sorted(rules[0].settings ^ rules[1].settings)
        if len(extra) > MAX_EXTRA:
            raise NotComputable("The two rules have too few symbols in common.")
        if _agree(rules, {}):
            return {"status": "equal", "settings": {}, "detail": None}
        # As few settings as possible, so that none is named without need.
        for count in range(1, len(extra) + 1):
            for symbols in combinations(extra, count):
                for values in product((0, 1), repeat=count):
                    settings = dict(zip(symbols, values, strict=True))
                    if _agree(rules, settings):
                        return {"status": "equal when", "settings": settings, "detail": None}
    except NotComputable as e:
        return {"status": "not computed", "settings": {}, "detail": str(e)}
    return {"status": "different", "settings": {}, "detail": None}


class _Rule:
    def __init__(self, steps):
        self.steps = []
        computed = [s["symbol"] for s in steps]
        for step in steps:
            if computed.count(step["symbol"]) > 1:
                raise NotComputable(f"The paper has more than one update of {step['symbol']}.")
            if step["gradient"]:
                self.gradient = step["symbol"]
            elif step["value"] is None:
                raise NotComputable(f"The step for {step['symbol']} could not be read.")
            elif not _is_schedule(step["value"]):  # a schedule is up to the user
                self.steps.append((step["symbol"], step["value"]))
        updated = [
            symbol for symbol, value in self.steps
            if symbol in _symbols(value) and symbol in ("\\theta", "x", "w")
        ]
        if len(updated) != 1:
            raise NotComputable("The update of the parameters was not found.")
        self.parameters = updated[0]
        used = set().union(*(_symbols(value) for _, value in self.steps))
        self.settings = used - {symbol for symbol, _ in self.steps} - {self.gradient, "t"}

    def run(self, start, settings, noise):
        """The parameters after each step. Averages start at zero, as in Adam."""
        state = {symbol: [0.0] * SIZE for symbol, _ in self.steps}
        state |= {symbol: [value] * SIZE for symbol, value in settings.items()}
        state[self.parameters] = start
        path = []
        for t, shift in enumerate(noise, 1):
            state["t"] = [float(t)] * SIZE
            # A made-up loss whose gradient depends on where the parameters are.
            state[self.gradient] = [
                p + s for p, s in zip(state[self.parameters], shift, strict=True)
            ]
            for symbol, value in self.steps:
                state[symbol] = _sum(value, state)
            path += state[self.parameters]
        return path


def _agree(rules, fixed):
    for trial in range(TRIALS):
        source = random.Random(trial)  # the same numbers every time
        names = sorted(rules[0].settings | rules[1].settings)
        settings = {name: source.uniform(0.1, 0.9) for name in names} | fixed
        start = [source.uniform(-2, 2) for _ in range(SIZE)]
        noise = [[source.gauss(0, 1) for _ in range(SIZE)] for _ in range(STEPS)]
        try:
            a, b = (rule.run(start, settings, noise) for rule in rules)
        except (ArithmeticError, ValueError) as e:
            if isinstance(e, NotComputable):
                raise
            return False  # such as a division by zero
        if not all(math.isclose(x, y, rel_tol=TOLERANCE, abs_tol=TOLERANCE)
                   for x, y in zip(a, b, strict=True)):
            return False
    return True


def _is_schedule(value):
    """Only an unknown function of the time step: "η = SetScheduleMultiplier(t)"."""
    if len(value) != 1:
        return False
    (term, number), = value.items()
    if number != 1 or len(term) != 1:
        return False
    (atom, exponent), = term
    return (
        isinstance(atom, tuple) and exponent == 1 and atom[0][0] == "\\"
        and atom[0] not in FUNCTIONS and _symbols(value) == {"t"}
    )


def _parts(atom):
    """The sums inside a closed atom."""
    if atom[0] in ("sum", "power"):
        return [dict(atom[1])]
    return [dict(part) for part in atom[1:]]


def _symbols(value):
    found = set()
    for term in value:
        for atom, _ in term:
            if isinstance(atom, str):
                found.add(atom)
            else:
                found.update(*map(_symbols, _parts(atom)))
    return found


def _sum(value, state):
    total = [0.0] * SIZE
    for term, number in value.items():
        line = [float(number)] * SIZE
        for atom, exponent in term:
            factor = _atom(atom, state)
            if exponent != 1:
                if exponent.denominator != 1 and min(factor) < 0:
                    raise ArithmeticError("root of a negative number")
                factor = [x ** float(exponent) for x in factor]
            line = [x * y for x, y in zip(line, factor, strict=True)]
        total = [x + y for x, y in zip(total, line, strict=True)]
    return total


def _atom(atom, state):
    if isinstance(atom, str):
        return state[atom]
    values = [_sum(part, state) for part in _parts(atom)]
    if atom[0] == "sum":
        return values[0]
    if atom[0] == "norm":
        return [math.hypot(*values[0])] * SIZE
    if atom[0] == "power":
        shift = {"t": 0, "t+1": 1, "t-1": -1}.get(atom[2])
        if shift is None:
            raise NotComputable(f"The power {atom[2]} could not be read.")
        return [x ** (state["t"][0] + shift) for x in values[0]]
    function = FUNCTIONS.get(atom[0])
    if not function:
        raise NotComputable(f"The paper leaves the function {atom[0]} open.")
    try:
        return [float(function(*args)) for args in zip(*values, strict=True)]
    except TypeError:
        raise NotComputable(f"The function {atom[0]} could not be read.") from None
