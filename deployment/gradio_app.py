import base64
import io
import os
from html import escape

import gradio as gr
import requests
from PIL import Image

API_URL = os.getenv("SUMMARIQ_API_URL", "http://localhost:8000").rstrip("/")


def send_feedback_to_api(name, rating, comments):
    payload = {"name": name, "rating": int(rating), "comments": comments}
    try:
        response = requests.post(f"{API_URL}/feedback", json=payload, timeout=10)
        response.raise_for_status()
    except requests.RequestException:
        return "❌ Error: Feedback not sent!"
    return "✅ Thank you! Your rating was recorded."


def base64_to_image(b64):
    return Image.open(io.BytesIO(base64.b64decode(b64)))


def summarize_via_api(path):
    if not path:
        raise gr.Error("Please choose a file first.")
    try:
        with open(path, "rb") as f:
            response = requests.post(
                f"{API_URL}/summarize",
                files={"file": (os.path.basename(path), f)},
                timeout=900,
            )
    except requests.RequestException as e:
        raise gr.Error("The SummarIQ API is not reachable.") from e

    if response.status_code != 200:
        try:
            message = response.json()["detail"]
        except (ValueError, KeyError):
            message = f"Error from backend: {response.status_code}"
        raise gr.Error(str(message))

    return render(response.json())


def render(data):
    """Build the page. Everything from the paper is escaped before it goes in."""
    html = f"<h2>{escape(data.get('title') or 'Untitled')}</h2>"
    if data.get("authors"):
        html += f"<p><b>Authors:</b> {escape(', '.join(data['authors']))}</p>"
    if data.get("ocr_pages"):
        pages = ", ".join(map(str, data["ocr_pages"]))
        html += f"<p><i>Read with OCR, so it may contain errors: page {pages}.</i></p>"
    if data.get("abstract_summary"):
        html += f"<h3>Abstract Summary</h3><p>{escape(data['abstract_summary'])}</p>"

    html += "<hr/><h3>Section Summaries</h3>"
    for sec in data.get("sections", []):
        html += (
            f"<h4>{escape(sec['section_name'])}</h4>"
            f"<p>{escape(sec['section_summary'])}</p>"
        )

    images = []
    html += "<h3>Important Equations</h3>"
    if data.get("source_type") == "pdf":
        html += "<p>Equations are only available for LaTeX uploads.</p>"
    for eq in data.get("important_equations", []):
        html += f"<p><b>{eq['equation_number']}</b>: {escape(eq['latex'])}</p>"
        if eq.get("raw_image_base64"):
            images.append(base64_to_image(eq["raw_image_base64"]))

    return html, images


# ===============================
#        GRADIO UI LAYOUT
# ===============================
with gr.Blocks() as demo:
    
    gr.Markdown("# 📘 SummarIQ ")

    with gr.Tabs():

        # -------------------- TAB 1 — SUMMARIZER --------------------
        with gr.Tab("Summarizer"):

            file = gr.File(
                label="Upload a paper (.pdf or .tex)", file_types=[".pdf", ".tex"]
            )
            html_output = gr.HTML()
            img_output = gr.Gallery()
            submit = gr.Button("Summarize")

            submit.click(
                summarize_via_api,
                inputs=file,
                outputs=[html_output, img_output]
            )

        # -------------------- TAB 2 — FEEDBACK ----------------------
        with gr.Tab("Feedback"):

            gr.Markdown("### 📝 Share Your Experience With SummarIQ")

            name = gr.Textbox(label="Your Name (optional)")
            rating = gr.Slider(minimum=1, maximum=5, step=1, value=5, label="Rate the Summarizer (1 - 5)")
            comments = gr.Textbox(label="Feedback", lines=5, placeholder="Write your thoughts...")

            submit_fb = gr.Button("Submit Feedback")
            fb_response = gr.HTML()

            submit_fb.click(
                send_feedback_to_api,
                inputs=[name, rating, comments],
                outputs=fb_response
            )

if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=7860)
