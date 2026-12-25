## 🚀 **SummarIQ – Understand Scientific Papers, Including Their Equations**
**Extract** • **Understand** • **Summarize** • **Compare**

SummarIQ does two things:

1. **Compare two papers.** Paste arXiv links, or upload PDF or LaTeX files.
   - **Any two papers:** problem, method, results, limitations, key equations and symbols side by side, each statement with its source. This needs a **language model** that you connect.
   - **Two papers about optimizers,** such as Adam and AdamW: how the update rule changed, step by step, with the evidence for each match. This uses fixed rules and, for arXiv links, no language model, so it needs **no API key**.
2. **Summarize a paper.** Paste an arXiv link, or upload a PDF or LaTeX file, and get the main result, contributions, method, results, limitations and key equations. Every sentence opens to the passage it came from. This needs a **language model** that you connect, see [Connect a model](#4-connect-a-model).

> **Status:** a prototype being turned into a real product, not online yet. The equation comparison is tested on real papers. Summaries from a real model (Gemini 3.5 Flash-Lite) were checked by hand on four papers, but not every sentence, so check what matters to you. See [PROJECT.md](PROJECT.md) for known limits and the plan.

---

## 🎥 System Demo Video

This video shows the first version. The page is new since then, and so is the equation comparison.

[![Watch the demo](https://img.youtube.com/vi/uZSs3ksrZ98/0.jpg)](https://youtu.be/uZSs3ksrZ98)

---

## Project Structure
```
├── src
│   ├── app.py                 FastAPI app
│   ├── config.py              settings from environment variables
│   ├── arxiv_client.py        metadata, LaTeX source and PDF from arXiv
│   ├── extractor/             PDF (text + OCR) and LaTeX, with macro expansion
│   ├── parsing.py             reads papers in a separate process, with a time limit
│   ├── models/                LLM backend and the T5 baseline
│   ├── passages.py            numbered passages and the check on each statement
│   ├── symbols.py, equations.py, matching.py
│   │                          what each symbol means, and which ones match in two papers
│   ├── algebra.py, equation_diff.py, number_check.py
│   │                          what changed between two update rules
│   ├── examples.py, examples.json
│   │                          saved results of the example pairs
│   ├── storage.py             finished results and daily limits, in Postgres or SQLite
│   ├── reviews.py             reviews from visitors, in Postgres or SQLite
│   ├── visitors.py            daily limit per visitor, in memory only
│   ├── countries.py           who may not use Gemini on its free plan
│   └── summarizer_kaggle.py   T5 server, run on a GPU machine
├── frontend                   the page: React, Tailwind, shadcn/ui, KaTeX
├── deployment                 server for the page and the API, docker-compose.yml
├── evaluation                 answer key for the equation comparison, and its score
├── tests
├── docs                       DEPLOY.md, and an early version of the plan as PDF
├── monitoring                 Prometheus and Grafana config, past reports
├── Notebooks                  training and experiments
├── documentation              course report, poster, figures
├── App design                 iOS prototype screens
├── Dockerfile                 the page and the API in one container
└── render.yaml                settings for Render
```

## Features

### Compare any two papers

- **Side by side:** what each paper says about its problem, contributions, method, results and limitations. Click a sentence to see its source
- **As written:** the key equations of both papers, with the page and number for a PDF
- **Symbols:** what each symbol means in each paper, and which ones both papers use. The same symbol can stand for different things, so both meanings are shown

Each paper is summarized on its own, so the page does not judge which one is better. The summaries are the same as under **Summarize**, and are not made twice. A new pair counts as two new papers. Symbols are matched by how they are written: `x` and a bold `x` are not the same.

### Compare the equations of optimizers step by step

- **What changed:** new and missing terms and factors, in one notation for both papers
- **Evidence:** click a step or a symbol to see the equation or sentence in each paper
- **"Not sure" instead of a guess:** two symbols count as the same only when a sentence or an equation in both papers shows it
- **Checked with numbers:** when both rules can be computed, they run on the same gradients. This finds, for example, that AdamW gives the same results as Adam when λ = 0 and η = 1

**Limits:** it works only for papers about optimizers. 28 papers are known to be readable, and the page lists them under "Which papers work?". For all others you get the two papers side by side, and the reason. Without a language model you get only the reason.

**Score:** on the 21 pairs of 7 papers in the [answer key](evaluation/ANSWER_KEY.md), it finds 121 of 121 differences, with no wrong ones. These papers were used during development, so expect less on others. [PROJECT.md](PROJECT.md) has the results on papers it was not built on.

### Summaries: what each input supports

| | arXiv link | LaTeX (.tex) | PDF with text | Scanned PDF |
|---|---|---|---|---|
| Title, abstract, sections | Yes | Yes | Yes | Yes, with OCR errors |
| Authors | Yes | Yes | No | No |
| Equations | Yes, if arXiv has the source | Yes | Copied by the model | Copied by the model |

A PDF can have up to 100 pages, of which 20 can be scans.

### Equations from a PDF
The text inside a PDF loses the layout of math, so SummarIQ sends images of the pages to the language model, which copies the equations into LaTeX. The model must accept images, as Gemini does. This is one more request for each PDF.

**The copy can be wrong.** In one test a symbol was missing from a formula at a lower image resolution. So each equation says its page and number: check it against the PDF. Only the first 30 pages are read, and fewer of a scan.

The same is used when **Compare** gets a PDF. In a test on two pairs of arXiv PDFs, 10 of 17 steps were as from the LaTeX source, the other 7 were "not sure" or missing, and none said something else. A third pair was refused. This is a small test, so use an arXiv link or the LaTeX file when you have one.

### Click to verify

The paper is split into numbered passages, and the model must cite them for every sentence. Click a sentence to read its source, with the page number for PDFs. A ⚠️ marks a sentence that cites no passage, or that has a number of two or more digits its source does not contain.

This check is simple. A sentence without a warning can still be wrong, so read the source when it matters. The T5 baseline does not cite sources.

### API

| Endpoint | What it does |
|---|---|
| `POST /compare-arxiv` | how the update rule changed between two arXiv papers, or `"kind": "overview"` with a summary of each |
| `POST /compare-files` | the same, when one or both papers are uploaded `.tex` or `.pdf` files |
| `POST /summarize-arxiv` | summary from an arXiv link or ID |
| `POST /summarize` | summary of a `.pdf` or `.tex` file |
| `POST /feedback` | saves a rating, a comment and which paper it is about |
| `GET /metrics` | numbers for Prometheus, not public |

### Limits and safety

- Each result is saved, so the same paper or pair is processed only once
- New work per day: 50 papers and 200 comparisons for everyone together, and 20 for one visitor. Visitor addresses are never stored
- Uploads are checked for type and size (20 MB)
- Papers are read in a separate process with a time limit

## Installation
### 1. Clone the repository
```
git clone https://github.com/Satyabratadas/SummarIQ.git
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
Skip this step if you only want to compare equations.

```
cp -n .env.example deployment/.env
```
Open `deployment/.env` and fill in three values, for any OpenAI-compatible API such as Gemini, Groq or a local Ollama:

| Setting | Value |
|---|---|
| `SUMMARIQ_LLM_URL` | the address of the API. For Gemini: `https://generativelanguage.googleapis.com/v1beta/openai` |
| `SUMMARIQ_LLM_API_KEY` | your key. For Gemini, create one in [Google AI Studio](https://aistudio.google.com/apikey) |
| `SUMMARIQ_LLM_MODEL` | a model name from the current list of your provider |

Git ignores this file. Never put a key anywhere else in the project. The text of each paper, and images of the pages of a PDF, are sent to the provider, which may charge for it or use it to improve its products, so check its terms.

The old T5 baseline still works with `SUMMARIQ_BACKEND=local` (after `pip install -r requirements-local.txt`), or with `remote` for a server started from `Notebooks/kaggle_server_run.ipynb`.

All settings are explained in [.env.example](.env.example).

## Run Locally (without Docker)
The page needs [Node.js](https://nodejs.org) 20.19 or newer. Build it once, and again after each change in `frontend/`:
```
cd frontend
npm ci
npm run build
cd ..
```
Then start SummarIQ in the project folder. The second line loads your settings. Leave it out if you skipped step 4.
```
conda activate summariq
set -a; source deployment/.env; set +a
python -m deployment.server
```
Open http://localhost:7860. After a change in `deployment/.env`, stop it with Ctrl+C and run the last two lines again.

**If the port is already in use,** choose another: `PORT=7870 python -m deployment.server`, then open http://localhost:7870.

### Try it
1. Open **Compare** and click **Adam → AdamW**. The result is saved with the app, so it opens at once.
2. Compare another pair, such as `1412.6980` and `1910.12249` (AdaMod). A new pair takes about half a minute.
3. With a model connected, compare two papers about anything else, such as `1706.03762` and `2106.09685`.
4. With a model connected, open **Summarize**, paste `1706.03762` and click a few sentences to check them against the paper.

| Message | What to do |
|---|---|
| SummarIQ cannot be reached | start SummarIQ again, and check the port |
| Build the page first | run the four lines for `frontend` above |
| SUMMARIQ_LLM_URL, SUMMARIQ_LLM_API_KEY and SUMMARIQ_LLM_MODEL ... | fill in all three, then load the file and start SummarIQ again |
| Only "Compare" is there | no key was loaded: load `deployment/.env` first, then start SummarIQ again |
| The model's free quota is used up | wait, or use another model or plan |
| The model is busy right now | wait a few minutes, or use another model |
| The model returned an error | check the key and the model name. The terminal shows the details |

## Run with Docker
To run only the page and the API, in one container as on a public host:
```
docker build -t summariq .
docker run -p 7860:7860 summariq
```
Then open http://localhost:7860. "Summarize" is hidden until a model is set: add `--env-file deployment/.env` after `docker run`.

To run everything, with monitoring:
```
cd deployment
docker compose up --build
```
This reads `deployment/.env` if it exists, and starts:
- **SummarIQ** → http://localhost:7860
- **Prometheus** → http://localhost:9090
- **Grafana** → http://localhost:3000

## Put it online
[docs/DEPLOY.md](docs/DEPLOY.md) has the steps for Google Cloud Run and Render, and how to check the limit per visitor and the blocked countries.

## API Usage
With SummarIQ on port 7860:
```
curl -H 'Content-Type: application/json' -d '{"paper": "1706.03762"}' http://localhost:7860/api/summarize-arxiv
curl -H 'Content-Type: application/json' -d '{"first": "1412.6980", "second": "1711.05101"}' http://localhost:7860/api/compare-arxiv
curl -F "file=@paper.pdf" http://localhost:7860/api/summarize
```
The page's server lets only these three, feedback and settings through. For the interactive documentation, run `python -m uvicorn src.app:app --port 8010` and open http://localhost:8010/docs.

To work on the page itself, keep that API running and start `npm run dev` in `frontend/`. Then open http://localhost:5180, which shows each change at once.

## Tests
```
conda activate summariq
python -m pytest
python -m ruff check .
cd frontend && npm test
```
The tests need no API key. GitHub runs them for every pull request, builds the Docker image and looks for secrets in new commits.

To score the equation comparison against the answer key, which reads the seven papers from arXiv:
```
python -m evaluation.score
```

## Monitoring (Prometheus + Grafana)
Only with Docker Compose. Prometheus collects requests, status codes, response times and feedback from the API, and CPU, memory, disk and network use from the machine. It also has alerts for slow answers and errors.

Grafana is at http://localhost:3000 (user `admin`, password from `GRAFANA_PASSWORD`, or `admin`). The dashboard is not loaded automatically. It is in `monitoring/grafana/summariq_graphana_dashboard.json`, and needs Prometheus as a data source, with the address `http://prometheus:9090`.

## iOS App Prototype
`App design/` has pictures of the planned screens: login, upload, processing and summary. There is no app yet.

## Roadmap
1. Put the page online
2. Click a symbol in an equation to see its meaning and where it was defined
3. Measure the quality of the summaries on a fixed set of papers
4. Test the equations copied from PDFs on more papers

[PROJECT.md](PROJECT.md) has the full plan and what is already done.

## Licence
The code is under the [MIT licence](LICENSE). This does not cover text quoted from papers, such as in `src/examples.json`, which belongs to the authors. The components in `frontend/src/components/react-bits` have [their own licence](frontend/src/components/react-bits/LICENSE.md), which does not allow passing them on by themselves. `src/countries.bin.gz` is made from the free country list of [DB-IP](https://db-ip.com), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [THIRD_PARTY.md](frontend/THIRD_PARTY.md) lists all code from others.
