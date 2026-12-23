import os
import re
from html import escape

import gradio as gr
import requests

API_URL = os.getenv("SUMMARIQ_API_URL", "http://localhost:8000").rstrip("/")
MATH = [
    {"left": "$$", "right": "$$", "display": True},
    {"left": "$", "right": "$", "display": False},
]
# Tall formulas in the last line would otherwise cause a second scrollbar.
CSS = ".result { padding-bottom: 12px !important; }"
PARTS = [
    ("tldr", "In short"),
    ("abstract_summary", "Abstract summary"),
    ("problem", "Problem"),
    ("contributions", "Contributions"),
    ("method", "Method"),
    ("results", "Results"),
    ("limitations", "Limitations"),
]


def post(path, timeout, **kwargs):
    try:
        response = requests.post(API_URL + path, timeout=timeout, **kwargs)
    except requests.RequestException as e:
        raise gr.Error("The SummarIQ API is not reachable.") from e
    if response.ok:
        return response.json()
    try:
        message = response.json()["detail"]
    except (ValueError, KeyError):
        message = f"Error from backend: {response.status_code}"
    raise gr.Error(message if isinstance(message, str) else "The input is not valid.")


def summarize(link, path):
    if path:
        with open(path, "rb") as f:
            data = post("/summarize", 900, files={"file": (os.path.basename(path), f)})
    elif link and link.strip():
        data = post("/summarize-arxiv", 900, json={"paper": link})
    else:
        raise gr.Error("Paste an arXiv link or choose a file first.")
    return render(data)


def send_feedback(name, rating, comments):
    post("/feedback", 10, json={
        "name": name, "rating": int(rating), "comments": comments,
    })
    return "✅ Thank you! Your feedback was recorded."


def safe(text):
    """Escape text from papers and models, leaving $math$ for KaTeX."""
    parts = re.split(r"(\$[^$]+\$)", text)
    for i, part in enumerate(parts):
        parts[i] = safe_math(part) if i % 2 else re.sub(
            r"([\\`*_\[\]#|~])", r"\\\1", escape(part, quote=False)
        )
    return "".join(parts)


def safe_math(latex):
    return latex.replace("<", r"\lt ").replace(">", r"\gt ")


def claims(value, passages):
    """Each statement opens to show the passages it came from."""
    if isinstance(value, str):  # T5 baseline: no sources
        return safe(value)
    return "\n".join(claim(c, passages) for c in value)


def claim(item, passages):
    # One HTML block without blank lines, so Markdown leaves it alone.
    mark = " ⚠️" if item["warning"] else ""
    body = f"<p><b>Check this:</b> {escape(item['warning'])}</p>" if item["warning"] else ""
    for number in item["sources"]:
        source = passages[str(number)]
        place = escape(source["section"])
        if source["page"]:
            place += f", page {source['page']}"
        body += f"<p><b>{place}</b></p><blockquote>{escape(source['text'])}</blockquote>"
    text = f"{escape(item['text'])}{mark}"
    return re.sub(
        r"\s*\n\s*", " ", f"<details><summary>{text}</summary>{body}</details>"
    )


def render(data):
    passages = data.get("passages", {})
    out = [f"## {safe(data.get('title') or 'Untitled')}"]
    if data.get("authors"):
        out.append(safe(", ".join(data["authors"])))
    if data.get("source_url"):
        out.append(f"[Open on arXiv]({data['source_url']})")
    if data.get("ocr_pages"):
        pages = ", ".join(map(str, data["ocr_pages"]))
        out.append(f"*Read with OCR, so it may contain errors: page {pages}.*")
    if data.get("truncated"):
        out.append("*This paper is long, so the ends of some sections were not read.*")

    if passages:
        out.append(
            "*Click any sentence to see where it comes from. "
            "⚠️ marks a sentence to check yourself.*"
        )

    for key, heading in PARTS:
        value = data.get(key)
        if value:
            out += [f"### {heading}", claims(value, passages)]

    equations = data.get("important_equations", [])
    if equations:
        out.append("### Key equations")
    elif data.get("source_type") == "pdf":
        out.append("*Equations are available for arXiv links and LaTeX files, not PDFs.*")
    for eq in equations:
        # A blank line would end the math block.
        latex = re.sub(r"\n\s*\n", "\n", safe_math(eq["latex"])).replace("$$", "")
        out.append(f"$$\n{latex}\n$$")
        if eq.get("explanation"):
            out.append(claims(eq["explanation"], passages))
        if eq.get("symbols"):
            out.append("\n".join(
                f"- {safe(s['symbol'])}: {safe(s['meaning'])}" for s in eq["symbols"]
            ))

    if data.get("sections"):
        out.append("### Section by section")
    for section in data.get("sections", []):
        out += [
            f"#### {safe(section['section_name'])}",
            claims(section["section_summary"], passages),
        ]
    return "\n\n".join(out)


def compare(first, second):
    if not (first and first.strip() and second and second.strip()):
        raise gr.Error("Paste two arXiv links first.")
    return render_diff(post("/compare-arxiv", 300, json={"first": first, "second": second}))


def formula(latex):
    """Inline math. A dollar sign or a line break inside would end it."""
    return "$" + re.sub(r"\s+", " ", safe_math(latex)).replace("$", "").strip() + "$"


CHANGES = {
    "term added": "New term", "term removed": "Term gone", "factor added": "New factor",
    "factor removed": "Factor gone", "function added": "New function around it",
    "function removed": "Function around it gone",
    "index added": "Can now change every step", "index removed": "No longer changes every step",
}
STATUS = [
    ("changed", "What changed"), ("added", "New in paper 2"), ("removed", "Only in paper 1"),
    ("not sure", "Not sure"),
]


def render_diff(data):
    first, second = data["papers"]
    out = [
        f"**Paper 1:** {paper_link(first)}  \n**Paper 2:** {paper_link(second)}",
        f"> {verdict(data['check'])}",
    ]
    if data["notation"]:
        names = ", ".join(notation(n) for n in data["notation"])
        out.append(f"Both papers are shown in the notation of paper 1. In paper 2, {names}.")

    for status, heading in STATUS:
        steps = [s for s in data["steps"] if s["status"] == status]
        if steps:
            out.append(f"### {heading}")
        for step in steps:
            out += render_step(step)
    same = [s for s in data["steps"] if s["status"] == "same"]
    if same:
        out.append("### The same in both")
        out.append("\n".join(
            details(formula(s["first"]["latex"]), evidence(s)) for s in same
        ))
    if data["symbols"]:
        out += [
            "### How the symbols were matched",
            "*Click a symbol to see the sentence or equation in each paper.*",
            "\n".join(symbol_match(row) for row in data["symbols"]),
        ]
    return "\n\n".join(out)


def paper_link(paper):
    note = " (read from the PDF)" if paper["source_type"] == "pdf" else ""
    return f"[{safe(paper['title'])}]({paper['url']}){note}"


def verdict(check):
    settings = " and ".join(formula(f"{k} = {v}") for k, v in check["settings"].items())
    fixed = " and ".join(map(formula, check["constant"]))
    fixed = f", as long as {fixed} stays the same" if fixed else ""
    return {
        "equal": "🟰 **Checked with numbers:** both update rules give the same results"
                 f"{fixed}.",
        "equal when": "🟰 **Checked with numbers:** both update rules give the same results "
                      f"when {settings}{fixed}.",
        "different": "↔️ **Checked with numbers:** the two update rules give different results.",
        "not computed": f"❔ **Not checked with numbers.** {plain_symbols(check['detail'] or '')}",
    }[check["status"]]


def plain_symbols(text):
    """The symbols in a message, such as \\phi, as math."""
    return re.sub(
        r"(\\[a-zA-Z]+(?:\{[^{}]*\})?(?:_\w)?)|([^\\]+|\\)",
        lambda m: formula(m[1]) if m[1] else safe(m[2]), text,
    )


def notation(name):
    old, new = name["symbol"], formula(name["shown"])
    if old.startswith("corrected "):
        return f"the corrected {formula(old.removeprefix('corrected '))} is written {new}"
    return f"{formula(old)} is written {new}"


def render_step(step):
    out = []
    for number, side in enumerate((step["first"], step["second"]), 1):
        if side:
            latex = r"\displaystyle " + (side["marked"] or side["latex"])
            out.append(f"Paper {number}:  {formula(latex)}")
    if step["changes"]:
        out.append("\n".join(
            f"- **{CHANGES[c['change']]}:** {formula(c['latex'])}"
            + (f" {'instead of' if c['change'].startswith('index') else 'in'} {formula(c['where'])}"
               if c["where"] else "")
            for c in step["changes"]
        ))
    if step["status"] == "not sure":
        out.append(
            f"⚠️ Nothing proves that these mean the same in both papers: "
            f"{', '.join(map(formula, step['unsure']))}."
            if step["unsure"] else "⚠️ This step could not be read well enough to compare it."
        )
    out.append(details("Show it as written in the paper", evidence(step)))
    return out


def evidence(step):
    body = ""
    for number, side in enumerate((step["first"], step["second"]), 1):
        if side:
            body += f"<p><b>Paper {number}{place(side)}</b><br>{formula(side['original'])}</p>"
            for skipped in side["skipped"]:
                body += (
                    f"<p>Next to it stands {formula(skipped.strip('$'))}, which is not a full "
                    "equation and was left out.</p>"
                )
    return body


def place(side):
    found = f": {escape(side['section'])}" if side["section"] else ""
    return found + (f", page {side['page']}" if side["page"] else "")


def symbol_match(row):
    sides = [side for side in (row["first"], row["second"]) if side]
    symbols = " → ".join(dict.fromkeys(formula(side["symbol"]) for side in sides))
    mark = {"same": "✅", "different": "↔️", "new": "🆕", "gone": "➖"}.get(row["status"], "❔")
    body = f"<p>{escape(row['reason'])}</p>"
    for number, side in enumerate((row["first"], row["second"]), 1):
        if side and side["quote"]:
            body += (
                f"<p><b>Paper {number}{place(side)}</b></p>"
                f"<blockquote>{quote_html(side['quote'])}</blockquote>"
            )
    return details(f"{mark} {symbols}: {row['status']}", body)


def quote_html(text):
    parts = re.split(r"(\$\$.+?\$\$|\$[^$]+\$)", text)
    return "".join(
        formula(part.strip("$")) if i % 2 else escape(part) for i, part in enumerate(parts)
    )


def details(summary, body):
    # One HTML block without blank lines, so Markdown leaves it alone.
    return re.sub(
        r"\s*\n\s*", " ", f"<details><summary>{summary}</summary>{body}</details>"
    )


with gr.Blocks(title="SummarIQ") as demo:
    gr.Markdown("# 📘 SummarIQ\nUnderstand a paper, including its equations.")

    with gr.Tab("Compare equations"):
        gr.Markdown(
            "See how the math changed between two papers, with proof for each match. "
            "Works for papers about optimizers."
        )
        with gr.Row():
            paper_1 = gr.Textbox(
                label="Paper 1: arXiv link or ID", placeholder="https://arxiv.org/abs/1412.6980"
            )
            paper_2 = gr.Textbox(
                label="Paper 2: arXiv link or ID", placeholder="https://arxiv.org/abs/1711.05101"
            )
        compare_button = gr.Button("Compare", variant="primary")
        gr.Examples(
            [
                ["https://arxiv.org/abs/1412.6980", "https://arxiv.org/abs/1711.05101"],
                ["https://arxiv.org/abs/1412.6980", "https://arxiv.org/abs/2302.06675"],
            ],
            [paper_1, paper_2], label="Try Adam with AdamW, or Adam with Lion",
        )
        difference = gr.Markdown(latex_delimiters=MATH, min_height=80, elem_classes="result")
        gr.on(
            [compare_button.click, paper_1.submit, paper_2.submit],
            compare, inputs=[paper_1, paper_2], outputs=difference,
        )

    with gr.Tab("Summarizer"):
        link = gr.Textbox(
            label="arXiv link or ID", placeholder="https://arxiv.org/abs/1706.03762"
        )
        file = gr.File(label="Or upload a paper", file_types=[".pdf", ".tex"])
        gr.Markdown(
            "Text is sent to an external AI service. "
            "Do not upload unpublished or confidential work."
        )
        submit = gr.Button("Summarize", variant="primary")
        output = gr.Markdown(latex_delimiters=MATH, min_height=80, elem_classes="result")
        gr.on(
            [submit.click, link.submit], summarize, inputs=[link, file], outputs=output
        )

    with gr.Tab("Feedback"):
        name = gr.Textbox(label="Your name (optional)")
        rating = gr.Slider(1, 5, value=5, step=1, label="Rating")
        comments = gr.Textbox(label="Comments", lines=5)
        send = gr.Button("Send feedback")
        status = gr.Markdown()
        send.click(send_feedback, inputs=[name, rating, comments], outputs=status)

if __name__ == "__main__":
    demo.launch(
        server_name="0.0.0.0", server_port=int(os.getenv("PORT", "7860")), css=CSS,
    )
