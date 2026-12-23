"""The answer key for Equation Diff, and the page to check it by hand.

To write ANSWER_KEY.md again: python -m evaluation.answer_key
"""
import re
import tomllib
from itertools import combinations
from pathlib import Path

FOLDER = Path(__file__).parent
PAGE = FOLDER / "ANSWER_KEY.md"


def load():
    return tomllib.loads((FOLDER / "answer_key.toml").read_text(encoding="utf-8"))


def pairs(key):
    return list(combinations(key["papers"], 2))


def differences(key, first, second):
    """Return {question: (answer of the first paper, answer of the second)}."""
    a, b = (key["papers"][paper]["answers"] for paper in (first, second))
    return {q: (a[q][0], b[q][0]) for q in key["questions"] if a[q][0] != b[q][0]}


def symbol_pairs(key, first, second):
    """Return {quantity: (symbol in the first paper, symbol in the second)}."""
    a, b = (key["papers"][paper]["symbols"] for paper in (first, second))
    return {q: (a[q], b[q]) for q in key["symbols"] if q in a and q in b}


def page(key):
    papers = key["papers"]
    out = [
        "# Answer key for Equation Diff",
        "Made from `answer_key.toml` by `python -m evaluation.answer_key`. Do not edit it here.",
        "To check it, open each paper at the algorithm named below and compare the equations "
        "and the answers. The 21 pairs at the end follow from those answers.",
        "Every answer is about the algorithm exactly as printed, not about what the text "
        "around it or later code does.",
    ]
    for paper in papers.values():
        lines, link = paper["lines"], f"https://arxiv.org/pdf/{paper['arxiv']}#page={paper['page']}"
        out += [
            f"## {paper['name']}",
            f"[arXiv {paper['arxiv']}]({link}), page {paper['page']}, {paper['algorithm']}",
            table(["Line", "Equation"], [[f"`{n}`", f"${plain(x)}$"] for n, x in lines.items()]),
            table(["Question", "Answer", "Shown by"], [
                [key["questions"][q], f"**{value}**", ", ".join(f"`{n}`" for n in proof)]
                for q, (value, *proof) in paper["answers"].items()
            ]),
        ]
    names = [paper["name"] for paper in papers.values()]
    out += [
        "## Symbols",
        "A dash means that the paper's algorithm does not have it.",
        table(["Quantity", *names], [
            [meaning, *(
                f"${paper['symbols'][q]}$" if q in paper["symbols"] else "–"
                for paper in papers.values()
            )] for q, meaning in key["symbols"].items()
        ]),
        "## The 21 pairs",
        "What differs between the two papers. Everything else is the same.",
    ]
    for first, second in pairs(key):
        out.append(f"### {papers[first]['name']} and {papers[second]['name']}")
        out.append("\n".join(
            f"- {key['questions'][q]} {x} → {y}"
            for q, (x, y) in differences(key, first, second).items()
        ))
    return "\n\n".join(out) + "\n"


def plain(latex):
    """GitHub does not know \\bm, and bold text is no math font there."""
    latex = re.sub(r"\\textit\{\\textbf\{(\w|\{\w\})\}\}", r"\\boldsymbol{\1}", latex)
    return latex.replace(r"\bm{", r"\boldsymbol{")


def table(head, rows):
    # A bare "|" would start a new column.
    rows = [[cell.replace(r"\|", r"\Vert ").replace("|", r"\vert ") for cell in r] for r in rows]
    return "\n".join(f"| {' | '.join(row)} |" for row in [head, ["---"] * len(head), *rows])


if __name__ == "__main__":
    PAGE.write_text(page(load()), encoding="utf-8")
    print(f"Wrote {PAGE}")
