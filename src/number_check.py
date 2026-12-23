"""Run two update rules on the same gradients and see when they agree.

The equations are used as they were read from the papers, so this also tests the
reading: a lost term or a wrong match shows up as different numbers. Nothing is
assumed about a function that a paper leaves open, such as φ in LAMB. What is
assumed is part of the result.
"""
import math
import random
import re
from fractions import Fraction
from itertools import combinations, product

SIZE = 3  # numbers in the parameter vector
STEPS = 10
TRIALS = 3
MAX_EXTRA = 5
TOLERANCE = 1e-9
PROJECTION = "\\Pi"
POWER = "p"  # "v^p" in Padam. Other letters can be an index or a transpose.
FUNCTIONS = {
    "\\max": max, "\\min": min,
    "\\sign": lambda x: (x > 0) - (x < 0),
    "\\diag": lambda x: x,  # every operation here is on single elements
    PROJECTION: lambda x: x,  # as when nothing leaves the allowed set
    "\\exp": math.exp, "\\log": math.log,
}


class NotComputable(ValueError):
    pass


def check(first, second, unsure=()):
    """Compare two rewritten update rules, see `equation_diff`.

    Returns {status, settings, detail, assumed, projection}. The status is
    "equal" (always), "equal when" (with `settings`, such as {"\\lambda": 0}),
    "different" (also with every choice of `_choices` for symbols that only one
    rule has) or "not computed". An equal result holds if the symbols in
    `assumed` mean the same in both papers, which nothing proves, and, with
    `projection`, where Π changes nothing. Rules that differ even so do differ.
    """
    assumed, projection = [], False
    def answer(status, settings=None, detail=None):
        return {
            "status": status, "settings": settings or {}, "detail": detail,
            "assumed": assumed, "projection": projection,
        }

    try:
        rules = [_Rule(first), _Rule(second)]
        if rules[0].parameters != rules[1].parameters:
            raise NotComputable("The two rules do not update the same symbol.")
        older = [s for rule in rules for s in rule.settings if re.search(r"_\{(?:[tk][+-]|0\})", s)]
        if older:
            raise NotComputable(f"It uses an older value, {older[0]}.")
        assumed = sorted(set(unsure) & rules[0].settings & rules[1].settings)
        projection = any(rule.projects for rule in rules)
        extra = sorted(rules[0].settings ^ rules[1].settings)
        if len(extra) > MAX_EXTRA:
            raise NotComputable("The two rules have too few symbols in common.")
        if _agree(rules, {}):
            return answer("equal")
        choices = _choices(rules)
        # As few settings as possible, so that none is named without need.
        for count in range(1, len(extra) + 1):
            for symbols in combinations(extra, count):
                for values in product(*(choices[s] for s in symbols)):
                    settings = dict(zip(symbols, values, strict=True))
                    if _agree(rules, settings):
                        return answer("equal when", {
                            s: v if isinstance(v, int) else str(v) for s, v in settings.items()
                        })
    except NotComputable as e:
        return answer("not computed", detail=str(e))
    return answer("different")


def _choices(rules):
    """Values to try for each symbol that only one rule has: {symbol: [...]}."""
    first, second = (sorted(a.settings - b.settings) for a, b in (rules, rules[::-1]))
    choices = {s: [0, 1] for s in first}
    # Papers also name things differently, and swap β and 1 − β.
    choices |= {s: [*map(Same, first), 0, 1, *map(Rest, first)] for s in second}
    for symbol in rules[0].powers ^ rules[1].powers:
        choices[symbol] = [Fraction(1, 2), 1]
    return choices


class Same(str):
    """The same value as another symbol."""

    def value(self, settings):
        return settings[self]


class Rest(str):
    """What another symbol leaves of 1."""

    def value(self, settings):
        return 1 - settings[self]

    def __str__(self):
        return f"1 - {super().__str__()}"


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
        for step in steps:
            if step["early"]:
                raise NotComputable(
                    f"The step for {step['symbol']} uses {min(step['early'])} before it is computed."
                )
        updated = [
            symbol for symbol, value in self.steps
            if symbol in _symbols(value) and symbol in ("\\theta", "x", "w")
        ]
        if len(updated) != 1:
            raise NotComputable("The update of the parameters was not found.")
        self.parameters = updated[0]
        used = set().union(*(_symbols(value) for _, value in self.steps))
        atoms = [atom for _, value in self.steps for atom in _closed(value)]
        self.projects = any(atom[0] == PROJECTION for atom in atoms)
        self.powers = {POWER} & {atom[2] for atom in atoms if atom[0] == "power"}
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
        settings = {name: source.uniform(0.1, 0.9) for name in names}
        settings |= {
            s: v.value(settings) if isinstance(v, str) else float(v) for s, v in fixed.items()
        }
        start = [source.uniform(-2, 2) for _ in range(SIZE)]
        noise = [[source.gauss(0, 1) for _ in range(SIZE)] for _ in range(STEPS)]
        try:
            a, b = (rule.run(start, settings, noise) for rule in rules)
            # With a step size of 0, any two rules agree.
            if fixed and a == rules[0].run(start, settings, noise[1:] + noise[:1]):
                return False
        except (ArithmeticError, ValueError) as e:
            if isinstance(e, NotComputable):
                raise
            if fixed:
                return False  # such as a division by zero
            raise NotComputable("The numbers of one rule become infinite or undefined.") from e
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


def _closed(value):
    """All closed atoms, also those inside others."""
    for term in value:
        for atom, _ in term:
            if not isinstance(atom, str):
                yield atom
                for part in _parts(atom):
                    yield from _closed(part)


def _symbols(value):
    found = {POWER for atom in _closed(value) if atom[0] == "power" and atom[2] == POWER}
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
        if atom[2] == POWER:
            if min(values[0]) < 0:
                raise ArithmeticError("power of a negative number")
            return [x ** state[POWER][0] for x in values[0]]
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
