## 🚀 **SummarIQ – AI-Powered Scientific Paper Summarizer**
**Extract** • **Understand** • **Summarize** • **Visualize (PDF + LaTeX)**
SummarIQ summarizes scientific papers from **PDF** or **LaTeX** files. It extracts the title, abstract and sections, summarizes each part with **T5-small**, and shows the key equations of LaTeX papers. Scanned PDFs are read with OCR.

> **Status:** a prototype being turned into a real product. See [PROJECT.md](PROJECT.md) for known limits and the plan.

This project includes:

-  **PDF input, with OCR for scanned pages**
-  **Summarization with T5-small** (BART was fine-tuned in the notebooks but is not served)
-  **LaTeX equation extraction & rendering**
-  **FastAPI backend**
-  **Gradio UI**
-  **Docker deployment**
-  **Prometheus + Grafana monitoring**
-  **iOS UI prototypes**
-  **Remote GPU inference (Kaggle)**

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
│   ├── extractor/             pdf_extractor.py (text + OCR), latex_extractor.py
│   ├── models/summarizer.py   summarization, remote or local T5
│   ├── equation_renderer/     LaTeX equation to image
│   └── summarizer_kaggle.py   model server, run on a GPU machine
├── deployment                 Dockerfile, docker-compose.yml, Gradio UI
├── monitoring                 Prometheus and Grafana config, past reports
├── tests
├── Notebooks                  training and experiments
├── documentation              report, poster, figures
└── App design                 iOS prototype screens
```

## Features

### What each input supports

| | LaTeX (.tex) | PDF with text | Scanned PDF |
|---|---|---|---|
| Title, abstract, sections | Yes | Yes | Yes, with OCR errors |
| Authors | Yes | No | No |
| Equations | Yes | No | No |

A PDF can have up to 100 pages, of which 20 can be scans.

### FastAPI Backend

- ```/summarize``` endpoint for `.pdf` and `.tex`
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
### 2.Create a virtual environment
```
python3 -m venv venv
source venv/bin/activate
```

### 3. Install dependencies
Python 3.11 or newer is required.
```
pip install -r requirements-dev.txt
```
Also install [Tesseract](https://tesseract-ocr.github.io/tessdoc/Installation.html) for scanned PDFs. Equation images need `pdflatex`, ImageMagick and Ghostscript; without them you still get the LaTeX.

`requirements_projects.txt` is the old environment used by the notebooks.

### 4. Choose where the model runs
- **Remote:** run `Notebooks/kaggle_server_run.ipynb` with your own `NGROK_AUTHTOKEN`, then set `SUMMARIQ_MODEL_URL` to its public URL.
- **Local:** `pip install -r requirements-local.txt` and leave `SUMMARIQ_MODEL_URL` empty.

All settings are listed in [.env.example](.env.example).

## Run with Docker
Docker uses the remote model.
```
cp .env.example deployment/.env    # then set SUMMARIQ_MODEL_URL
cd deployment
docker compose up --build
```
This starts:
- **FastAPI** → http://localhost:8000
- **Gradio UI** → http://localhost:7860
- **Prometheus** → http://localhost:9090
- **Grafana** → http://localhost:3000

## Run Locally (without Docker)
### Start FastAPI server
```
uvicorn src.app:app --reload --port 8000
```
## Start Gradio UI
```
python deployment/gradio_app.py
```

## API Usage
### Endpoint
```
POST /summarize
```
### Example (cURL)
```
curl -X POST -F "file=@paper.pdf" http://localhost:8000/summarize
```
### Output Example
See [api_response.json](src/utils/response_server/api_response.json).

## Tests
```
pytest
ruff check .
```

## Model Pipeline

- Receive LaTeX/PDF
- Extract sections & equations
- Preprocess scientific text
- Summarize using T5
- Produce structured JSON output
- Render LaTeX equations
- Display summary in Gradio / iOS UI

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
