"""Score Equation Diff against the answer key.

The report of a pair is read with fixed rules, as a person would who believes
all of it: what it shows for only one of the papers is a difference, and what it
does not mention is the same. A wrong "same" therefore counts as a missed
difference, and "not sure" is counted on its own, never as right.

To read the seven papers from arXiv and score them: python -m evaluation.score
"""
import json
import re
from collections import Counter
from pathlib import Path

from evaluation.answer_key import differences, load, pairs, symbol_pairs
from src.equation_diff import PROJECTION, diff
from src.equations import AVERAGE, CORRECTED, LARGEST, PARAMETERS, VARIANCE, canonical

RIGHT, WRONG, MISSED, UNSURE = "right", "wrong", "missed", "not sure"
DEFAULT = {"second_average": "none", "step_size": None}  # the others: "no"
# What shows that a paper has something, in any formula the report gives for it.
SIGNS = {
    "maximum": r"\\max(?![a-z])",
    "sign": r"\{?sign\}?",
    "weight_decay": r"\\lambda",
    "layer_scaling": r"\\phi|\\\|",
    "rectified": r"\\rho",
    "projection": r"\\Pi",
}

NORM = re.compile(r"\\\|.*?\\\|")


def read_report(found, questions):
    """Return {question: "same", "not sure" or (answer 1, answer 2)}."""
    averages = [_averages(found["steps"], side) for side in ("first", "second")]
    sure, open_ = ([], []), ([], [])  # formulas for one paper only, per paper
    indexed = {}, {}  # what the report says can change every step, per paper
    for step in found["steps"]:
        for i, side in enumerate(("first", "second")):
            if step["status"] == "changed":
                own = {c["latex"]: c["change"] for c in step["changes"]
                       if c["change"].endswith(("removed", "added")[i])}
                sure[i].extend((x, False) for x, c in own.items() if not c.startswith("index"))
                if any(c.startswith("index") for c in own.values()):
                    if step["symbol"] in PARAMETERS:
                        indexed[i]["step_size"] = "can change per step"
                    elif averages[i].get(_left(step[side])) == "g":
                        indexed[i]["beta1_changes"] = "yes"
            elif step["status"] == ("removed", "added")[i]:
                sure[i].append((step[side]["original"], True))
            elif step["status"] == "not sure":
                open_[i].append((step[side]["original"], True))
    one, two = (_answers(sure[i], averages[i]) | indexed[i] for i in (0, 1))
    maybe = [_answers(sure[i] + open_[i], averages[i]) | indexed[i] for i in (0, 1)]
    verdicts = {}
    for q in questions:
        a, b = one[q], two[q]
        if (maybe[0][q], maybe[1][q]) != (a, b):
            verdicts[q] = UNSURE
        else:
            verdicts[q] = "same" if a == b else (a, b)
    return verdicts


def _left(side):
    text, symbols = canonical(side["original"])
    return symbols[int(text[1:text.index(">")])]


def _averages(steps, side):
    """{symbol: what it is the moving average of}, from every step of a paper."""
    found = {}
    for step in steps:
        if step[side]:
            text, symbols = canonical(step[side]["original"])
            for m in AVERAGE.finditer(text):
                if m[1] == m[3]:
                    found[symbols[int(m[1])]] = "g²" if m[5] else "g"
            for m in VARIANCE.finditer(text):
                found[symbols[int(m[1])]] = "(g − m)²"
    return found


def _answers(formulas, averages):
    """What a paper has, going by the formulas that are shown for it alone."""
    has = {}
    for latex, whole_step in formulas:
        latex = PROJECTION.sub(r"\\Pi", latex)
        for q, pattern in SIGNS.items():
            # The λ inside the norm of LAMB scales the update, it is no decay term.
            shown = NORM.sub("", latex) if q == "weight_decay" else latex
            if re.search(pattern, shown):
                has[q] = "yes"
        text, symbols = canonical(latex)
        left = symbols[int(text[1:text.index(">")])] if whole_step and text[0] == "<" else None
        kind = averages.get(left) if not CORRECTED.search(text) else None
        if "\\epsilon" in latex:
            has["epsilon_average" if kind else "epsilon_update"] = "yes"
        if kind and kind != "g":
            has["second_average"] = kind
        if kind == "g" and re.search(r"\\beta_\{?1t", latex):
            has["beta1_changes"] = "yes"
        if any(m[1] != m[3] for m in AVERAGE.finditer(text)):
            has["mixed_gradient"] = "yes"
        if LARGEST.search(text):
            has["maximum"] = "yes"
        if whole_step and re.search(r"1-<\d+>\^t", text):  # also inside RAdam's l
            for symbol in symbols:
                if symbol in averages:
                    q = "m_corrected" if averages[symbol] == "g" else "second_corrected"
                    has[q] = "yes"
        if "SetScheduleMultiplier" in latex:
            has["step_size"] = "constant times a schedule"
    return {q: has.get(q, DEFAULT.get(q, "no")) for q in (*SIGNS, *(
        "second_average", "m_corrected", "second_corrected", "epsilon_update",
        "epsilon_average", "mixed_gradient", "step_size", "beta1_changes",
    ))}


def judge(verdict, truth):
    """Compare one verdict with the key: `truth` is (answer 1, answer 2) or None."""
    if verdict == UNSURE:
        return UNSURE
    if verdict == "same":
        return MISSED if truth else RIGHT
    # The report leaves out an answer (None) that it cannot tell.
    fits = truth and all(v in (None, t) for v, t in zip(verdict, truth, strict=True))
    return RIGHT if fits else WRONG


def judge_symbols(rows, truth):
    """{quantity: result} for the symbols that both papers have."""
    same = {
        row["first"]["symbol"]: row["second"]["symbol"] for row in rows if row["status"] == "same"
    }
    results = {}
    for quantity, (x, y) in truth.items():
        if same.get(x) == y:
            results[quantity] = RIGHT
        elif x in same or y in same.values():
            results[quantity] = WRONG
        else:
            results[quantity] = UNSURE
    return results


def score(papers, key):
    """Return one row per pair: {pair, questions, symbols}, each with its results."""
    rows = []
    for first, second in pairs(key):
        found = diff(papers[first], papers[second])
        truth = differences(key, first, second)
        verdicts = (
            read_report(found, key["questions"]) if found
            else dict.fromkeys(key["questions"], UNSURE)
        )
        rows.append({
            "pair": (first, second),
            "questions": {
                q: {"said": v, "key": truth.get(q), "result": judge(v, truth.get(q))}
                for q, v in verdicts.items()
            },
            "symbols": judge_symbols(
                found["symbols"] if found else [], symbol_pairs(key, first, second)
            ),
        })
    return rows


def summary(rows):
    """Counts over all pairs."""
    asked = [x for row in rows for x in row["questions"].values()]
    return {
        "differences": Counter(x["result"] for x in asked if x["key"]),
        "same": Counter(x["result"] for x in asked if not x["key"]),
        "symbols": Counter(r for row in rows for r in row["symbols"].values()),
    }


def main():
    from src.symbols import load as read_paper

    key = load()
    papers = {}
    for name, paper in key["papers"].items():
        print(f"Reading {paper['name']} ({paper['arxiv']})")
        papers[name] = read_paper(paper["arxiv"])[1]
    rows = score(papers, key)
    for row in rows:
        print("\n" + " and ".join(key["papers"][p]["name"] for p in row["pair"]))
        for q, x in row["questions"].items():
            if x["result"] != RIGHT:
                truth = " → ".join(x["key"]) if x["key"] else "same"
                said = x["said"] if isinstance(x["said"], str) else " → ".join(map(str, x["said"]))
                print(f"  {x['result'].upper()}: {key['questions'][q]} Key: {truth}. Said: {said}.")
        for q, result in row["symbols"].items():
            if result != RIGHT:
                print(f"  {result.upper()}: symbol for {key['symbols'][q]}")
    print()
    for name, counts in summary(rows).items():
        print(f"{name}: {sum(counts.values())}, " + ", ".join(
            f"{result} {counts[result]}" for result in (RIGHT, WRONG, MISSED, UNSURE)
        ))
    out = Path(__file__).parent / "score_summariq.json"
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
