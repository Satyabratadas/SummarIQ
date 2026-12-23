## 🚀 **SummarIQ – AI-Powered Scientific Paper Summarizer**
**Extract** • **Understand** • **Summarize** • **Visualize (PDF + LaTeX)**
Paste an **arXiv link**, or upload a **PDF** or **LaTeX** file, and get a structured summary: the main result, contributions, method, results, limitations, and the key equations with their symbols explained. Scanned PDFs are read with OCR.

> **Status:** a prototype being turned into a real product. See [PROJECT.md](PROJECT.md) for known limits and the plan.

This project includes:

-  **arXiv, PDF and LaTeX input, with OCR for scanned pages**
-  **Summaries from any OpenAI-compatible LLM**, with T5-small kept as a baseline
-  **Click to verify:** every sentence opens to the passage it came from
-  **Compare equations:** how the update rule changed between two optimizer papers, with the evidence for each match
-  **Equation extraction, rendered in the browser**
-  **FastAPI backend**
-  **Gradio UI**
-  **Docker deployment**
-  **Prometheus + Grafana monitoring**
-  **iOS UI prototypes**

---

## 🎥 System Demo Video

Watch the system in action:

[![Watch the demo](https://img.youtube.com/vi/uZSs3ksrZ98/0.jpg)](https://youtu.be/uZSs3ksrZ98)

---

## Project Structure
```
├── src
│   ├── app.py                 FastAPI app
│   ├── config.py              settings from environment variables
│   ├── arxiv_client.py        metadata, LaTeX source and PDF from arXiv
│   ├── extractor/             PDF (text + OCR) and LaTeX, with macro expansion
│   ├── models/                LLM backend and the T5 baseline
│   ├── passages.py            numbered passages and the check on each statement
│   ├── symbols.py, equations.py, matching.py
│   │                          what each symbol means, and which ones match in two papers
│   ├── algebra.py, equation_diff.py, number_check.py
│   │                          what changed between two update rules
│   ├── parsing.py             reads papers in a separate process, with a time limit
│   ├── storage.py             SQLite: finished summaries, daily limit, feedback
│   └── summarizer_kaggle.py   model server, run on a GPU machine
├── deployment                 docker-compose.yml, Gradio UI, one-container server
├── monitoring                 Prometheus and Grafana config, past reports
├── tests
├── Notebooks                  training and experiments
├── documentation              report, poster, figures
└── App design                 iOS prototype screens
```

## Features

### What each input supports

| | arXiv link | LaTeX (.tex) | PDF with text | Scanned PDF |
|---|---|---|---|---|
| Title, abstract, sections | Yes | Yes | Yes | Yes, with OCR errors |
| Authors | Yes | Yes | No | No |
| Equations | Yes, if arXiv has the source | Yes | No | No |

A PDF can have up to 100 pages, of which 20 can be scans.

### Click to verify

The paper is split into numbered passages, and the model must cite them for every sentence. Click a sentence to read its source, with the page number for PDFs. A ⚠️ marks a sentence that cites no passage, or that has a number of two or more digits its source does not contain.

This check is simple. A sentence without a warning can still be wrong, so read the source when it matters. The T5 baseline does not cite sources.

### FastAPI Backend

- ```/compare-arxiv``` for how the update rule changed between two arXiv papers about optimizers (needs no language model)
- ```/summarize-arxiv``` for an arXiv link or ID
- ```/summarize``` for `.pdf` and `.tex` files
- Each paper is processed once, then served from the cache
- Daily limit on new papers, to protect the LLM quota, and one on new comparisons. One visitor can only use a part of them
- Upload size and type checks
- JSON structured output

### Gradio UI

- Upload interface
- Real-time response
- Feedback collection

### Deployment

- Dockerfile + docker-compose
- Separate services for API, Gradio, Prometheus
- Works on local + cloud environments

### Monitoring

- Prometheus for metric scraping
- Grafana dashboards
- Custom metric: ```summariq_feedback_total```

### iOS Mobile App Prototype
- Screens included in ```App design/```
- Designed for future live deployment

## Installation
### 1. Clone the repository
```
git clone https://github.com/yourusername/SummarIQ.git
cd SummarIQ
```
### 2. Create a conda environment
```
conda create -n summariq python=3.11
conda activate summariq
```
Run `conda activate summariq` again in every new terminal before you use the commands below. To install conda, see the [conda guide](https://docs.conda.io/projects/conda/en/stable/user-guide/install/index.html).

### 3. Install dependencies
In the active `summariq` environment:
```
pip install -r requirements-dev.txt
```
Also install [Tesseract](https://tesseract-ocr.github.io/tessdoc/Installation.html) for scanned PDFs.

`requirements_projects.txt` is the old environment used by the notebooks.

### 4. Connect a model
Set `SUMMARIQ_LLM_URL`, `SUMMARIQ_LLM_API_KEY` and `SUMMARIQ_LLM_MODEL` for any OpenAI-compatible API, such as Gemini, Groq or a local Ollama.

The T5 baseline is still available with `SUMMARIQ_BACKEND=local` (after `pip install -r requirements-local.txt`), or `remote` for a server started from `Notebooks/kaggle_server_run.ipynb`.

All settings are listed in [.env.example](.env.example).

## Run with Docker
```
cp .env.example deployment/.env    # then fill in the SUMMARIQ_LLM_ values
cd deployment
docker compose up --build
```
This starts:
- **FastAPI** → http://localhost:8000
- **Gradio UI** → http://localhost:7860
- **Prometheus** → http://localhost:9090
- **Grafana** → http://localhost:3000

To run only the page and the API, in one container as on a public host:
```
docker build -t summariq .
docker run -p 7860:7860 summariq
```
[docs/DEPLOY.md](docs/DEPLOY.md) explains how to put it online.

## Run Locally (without Docker)
Use two terminals, both in the project folder.
### Start FastAPI server
```
conda activate summariq
python -m uvicorn src.app:app --reload --port 8000
```
### Start Gradio UI
```
conda activate summariq
python -m deployment.gradio_app
```
Then open http://localhost:7860. The "Compare equations" tab works without a model or an API key.

## API Usage
```
curl -H 'Content-Type: application/json' -d '{"paper": "1706.03762"}' http://localhost:8000/summarize-arxiv
curl -H 'Content-Type: application/json' -d '{"first": "1412.6980", "second": "1711.05101"}' http://localhost:8000/compare-arxiv
curl -F "file=@paper.pdf" http://localhost:8000/summarize
```
Interactive documentation is at http://localhost:8000/docs.

## Tests
```
conda activate summariq
python -m pytest
python -m ruff check .
```

## Monitoring (Prometheus + Grafana)
Metrics collected:
- API latency (p50, p90, p95)
- Total requests
- Feedback count ```summariq_feedback_total```
- CPU/RAM usage
- Error rates
Dashboards:
- Grafana → http://localhost:3000
- Prometheus → http://localhost:9090

## iOS App Prototype
Located in ```App design/```:
Includes:
- Login screen
- Upload screen
- Processing screen
- Summary UI design
Powered by SwiftUI (planned for Phase 2 deployment).

## Roadmap
**Phase 2**
- Fine-tuned summarization (domain-specific)
- Full iOS app integration
- Deploy backend to AWS/GCP
- Real-time feedback storage in DB (MongoDB/PostgreSQL)
- Advanced Grafana dashboards
- Semantic equation understanding
- User accounts + authentication

## Licence
The code is under the [MIT licence](LICENSE). This does not cover the papers in `src/data` and the text quoted from papers, such as in `src/examples.json`. They belong to their authors.
