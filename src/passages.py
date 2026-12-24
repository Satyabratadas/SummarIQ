"""Split a paper into numbered passages that a summary can point to."""
import re

from src.extractor.latex_extractor import readable
from src.extractor.latex_macros import expand

FORMULA = re.compile(r"(\$\$.+?\$\$|(?<!\\)\$(?:\\.|[^$\\])+\$)", re.S)
MIN_CHARS = 200
MAX_CHARS = 1200


def number_passages(paper):
    """Return [{id, section, page, text, display}], section 0 being the abstract."""
    abstract = paper.get("abstract_latex") or paper.get("abstract", "")
    return _number([{"name": "Abstract", "latex": abstract}, *paper["sections"]], paper)


def number_appendix(paper):
    """The passages after the references, with IDs that follow the main ones.

    Summaries leave them out, but update rules are often written there.
    """
    return _number(
        paper.get("appendix", []), paper, len(paper["passages"]), len(paper["sections"]) + 1,
    )


def number_updates(paper):
    """The update lines rebuilt from a PDF, under the passage they stand in."""
    found = {}
    for update in paper.get("updates", []):
        # One entry per arrow on the page, in reading order.
        arrows = [
            p for p in paper["passages"] if p["page"] == update["page"]
            for _ in range(p["display"].count("←"))
        ]
        for number, latex in update["lines"]:
            if number < len(arrows):
                passage = arrows[number]
                found.setdefault(passage["id"], (passage, []))[1].append(latex)
    return [
        {**passage, "display": " ".join(f"${line}$" for line in lines)}
        for passage, lines in found.values()
    ]


def all_passages(paper):
    return paper["passages"] + paper.get("appendix_passages", [])


def _number(sections, paper, used=0, first=0):
    macros = paper.get("macros", {})
    passages = []
    for index, section in enumerate(sections, first):
        for text, page in _split(section):
            shown = text
            if "latex" in section:
                shown = join_formulas(readable(expand(text, macros)))
            if not re.search(r"\w{3}", shown):
                continue  # only layout commands
            passages.append({
                "id": used + len(passages) + 1,
                "section": index,
                "section_name": section["name"],
                "page": page,
                "text": text,
                "display": shown,
            })
    return passages


def join_formulas(text):
    """"$a$ = $b$" and "$a/$max$(b)$" are each one formula, typed in parts."""
    start, *parts = FORMULA.split(text)  # text and formulas in turn
    joined = [start]
    for formula, after in zip(parts[::2], parts[1::2], strict=True):
        word = joined[-1].strip()
        before = joined[-2] if len(joined) > 1 else "$$"
        if not before.startswith("$$") and not formula.startswith("$$") and (
            word == "=" or word in ("max", "min") and formula.startswith("$(")
        ):
            joined[-2:] = [f"{before[:-1]} {word if word == '=' else chr(92) + word} {formula[1:]}"]
        else:
            joined.append(formula)
        joined.append(after)
    return "".join(joined)


def _split(section):
    if "pages" in section:  # PDF: [(page number, text)]
        for page, text in section["pages"]:
            for chunk in _pack(_sentences(text), " "):
                yield chunk, page
        return
    text = section.get("latex") or section.get("content", "")
    paragraphs = []
    for paragraph in re.split(r"\n\s*\n", text):
        paragraph = paragraph.strip()
        if len(paragraph) > MAX_CHARS:
            paragraphs += _pack(_sentences(paragraph), " ")
        elif paragraph:
            paragraphs.append(paragraph)
    for chunk in _pack(paragraphs, "\n\n", MIN_CHARS):
        yield chunk, None


def _sentences(text):
    return re.split(r"(?<=[.!?])\s+(?=[A-Z\\$])", text)


def _pack(parts, joiner, enough=MAX_CHARS // 2):
    """Join neighbours until a chunk is long enough, without passing MAX_CHARS."""
    chunks, current = [], ""
    for part in parts:
        if current and (
            len(current) >= enough or len(current) + len(part) > MAX_CHARS
        ):
            chunks.append(current)
            current = ""
        current = current + joiner + part if current else part
    if current:
        chunks.append(current)
    return chunks


NUMBER = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)*(?![\w])")


def check_claim(text, cited):
    """Return a warning for the reader, or None. A cheap check, not a proof."""
    if not cited:
        return "No source given for this statement."
    # Also as shown to the reader: a macro of the authors can hide a number.
    source = " ".join(p["text"] + " " + p.get("display", "") for p in cited).replace("{,}", ",")
    known = {n.replace(",", "") for n in re.findall(r"\d+(?:[.,]\d+)*", source)}
    missing = [
        n for n in dict.fromkeys(NUMBER.findall(text))
        # Single digits are often written as words, or only count things.
        if len(n) > 1 and n.replace(",", "") not in known
    ]
    if missing:
        return f"Not found in the source: {', '.join(missing)}."
    return None
