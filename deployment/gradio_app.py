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


with gr.Blocks(title="SummarIQ") as demo:
    gr.Markdown("# 📘 SummarIQ\nUnderstand a paper, including its equations.")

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
        output = gr.Markdown(latex_delimiters=MATH, min_height=80)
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
    demo.launch(server_name="0.0.0.0", server_port=int(os.getenv("PORT", "7860")))
