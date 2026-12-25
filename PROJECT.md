# SummarIQ — Project Plan

Status: planning. This document describes where the project stands today, what is
wrong with it, and the plan to turn it from a course prototype into a tool that
researchers would actually use.

---

## 1. The problem worth solving

A researcher triaging papers has a PDF (or an arXiv link), not a `.tex` file. They
want to know in two minutes: what is claimed, how it was done, what the key
equations mean, and whether the paper is worth a full read. They also need to
trust the answer, which means every statement in the summary must be traceable
back to a passage in the paper.

**Product goal:** give SummarIQ a PDF or an arXiv ID and get back a structured,
source-grounded summary with the key equations rendered and explained.

What makes this more than a generic "chat with PDF" tool:

- Math-aware: equations are extracted as LaTeX, ranked, rendered and explained
  with their symbols defined. Most summarizers drop or garble math.
- Grounded: each summary point links to the section/paragraph it came from.
- Measured: quality is tracked on a fixed evaluation set, not judged by eye.

## 2. Where the project stands today

Pipeline: `.tex` upload → regex extraction → regex cleaning → T5-small (hosted on
a Kaggle notebook behind ngrok) → JSON → Gradio UI. Prometheus + Grafana for
metrics.

### 2.1 Product gaps

| Gap | Detail |
|---|---|
| LaTeX only | `/summarize-latex` accepts a single `.tex` file. The README advertises PDF support, but the only PDF code (`src/extractor/extract_usingcv.py`) is an unused script that crops contours with OpenCV and produces no LaTeX. |
| Single-file LaTeX only | `\input`/`\include` are not followed, so multi-file arXiv sources (the common case) lose most of their content. |
| Inference is not deployable | `SummarizerRemote` calls a hard-coded ngrok URL that only works while a Kaggle notebook is running. |

### 2.2 Quality problems (why the summaries are weak)

1. **The served model is stock `t5-small`.** The fine-tuned BART from
   `Notebooks/bart_train.ipynb` is never served. T5-small is not an instruction
   model, so the long prompts are echoed back into the output, which is why
   `strip_prompt_artifacts` exists with 20+ regexes. Leaked prompt text is still
   visible in `src/utils/response_server/api_response.json`.
2. **`clean_text` destroys the meaning.** It deletes all math, every
   parenthetical, every single-letter word and all non-ASCII characters. The
   model receives sentences like "Let be complex projective variety and its
   rational endomorphism" — the subject of the sentence is gone before
   summarization starts.
3. **Chunking does not summarize.** Sections are split into blind 180-word
   chunks, each chunk is summarized independently and the results are
   concatenated. There is no cross-chunk context and little real compression.
   Abstract input is truncated at 512 tokens.
4. **Equation ranking is fitted to one paper.** `score_equation` rewards
   literal symbols such as `I_f` and `K_X`. The extractor keeps only the first
   10 matches, counts every inline `$x$` as an equation, and misses `align*`,
   `equation*`, `gather`, `multline`.
5. **Extraction is fragile regex.** Nested braces in `\title{}`, comments,
   custom macros, `\subsection`, and papers without `\section` are not handled.

### 2.3 Evaluation problems

- The only numbers (ROUGE-1 39.0 / ROUGE-2 15.7 / ROUGE-L 24.2, 300 validation
  papers from `ccdv/arxiv-summarization`) belong to a BART-base run that is not
  the deployed model, and they measure abstract generation, not the
  section-wise output the product returns.
- No measurement of extraction quality, faithfulness, or equation selection.
- `summariq_prediction_confidence` is hard-coded to `1.0`.
- The SHAP/Fairlearn notebook uses a tree explainer on a different model; it
  says nothing about the summarizer.

### 2.4 Engineering problems

- **A live ngrok auth token is committed** in `Notebooks/kaggle_server_run.ipynb`.
  It must be revoked in the ngrok dashboard; removing it from the file is not
  enough because it stays in git history.
- `alert_rules.yml` is never mounted into the Prometheus container, so no alert
  can fire.
- The Docker image installs torch, transformers and a full TeX Live even though
  inference is remote; `requirements.txt` is not used by the Dockerfile and is
  missing `prometheus_client`; `requirements_projects.txt` contains
  TensorFlow-macOS but not torch/transformers.
- Imports only work because of how `PYTHONPATH` and the working directory happen
  to line up (`app:app` vs `src.models...`).
- No tests, no CI, no config management, no upload size/type validation, no
  request timeouts, bare `except`, CORS `*` with credentials.
- `summarizer_local.py` and `summarizer_remote.py` are ~230 duplicated lines.
- Feedback comments are counted in Prometheus and then discarded.
- User-supplied LaTeX is compiled with `pdflatex` on the server.
- `__pycache__/` and sample PDFs are tracked in git.

## 3. Target design

```
 PDF upload ─┐
 arXiv ID  ──┼─► Ingest router ─► Paper (one canonical schema) ─► Summarize ─► Verify ─► API / UI
 .tex / zip ─┘        │                     │                        │           │
                      │                     └─► Equation rank+explain            └─► Store + cache
                      └─ arXiv ID: use LaTeX source when it exists, else the PDF
```

### 3.1 Ingestion — three inputs, one schema

- **arXiv ID / URL (new, highest value).** Download the e-print source. When
  LaTeX is available, parse it — this is the most accurate path and reuses the
  existing strength of the project. Fall back to the PDF otherwise.
- **PDF (new).** Use a document-layout model that outputs section structure and
  formulas as LaTeX. Candidates to benchmark on our own data before choosing:
  Docling, Marker, MinerU, Nougat (formulas), GROBID (metadata, references,
  section tree). Check licences before committing to one; several are
  copyleft or restrict commercial use.
- **LaTeX (improve).** Accept a `.zip`/`.tar.gz` project, resolve `\input`,
  strip comments, expand simple `\newcommand` macros, and replace the regexes
  with a real parser (`pylatexenc` or `TexSoup`, or LaTeXML for hard cases).

All three produce the same `Paper` object (pydantic): metadata, a section tree
of paragraphs with stable IDs, equations with label, surrounding context and
reference count, plus figure/table captions and the bibliography. Everything
downstream depends only on this schema.

### 3.2 Summarization

- A `Summarizer` interface with interchangeable backends:
  - **LLM backend (default):** a hosted LLM API, or a self-hosted open model
    behind an OpenAI-compatible server. This is the only option that handles
    full-paper context and math-heavy text well enough for real users.
  - **Seq2seq backend (baseline):** a long-input model (LED / LongT5 /
    PEGASUS-X) fine-tuned on `ccdv/arxiv-summarization`, kept as a measured,
    cheap, offline baseline. Replaces T5-small and the ngrok tunnel.
- Keep the math in the text. Stop deleting it; pass LaTeX through.
- Section-aware map-reduce: summarize each section with the abstract as shared
  context, then compose the final structured output — TL;DR, problem,
  contributions, method, results, limitations.
- Structured JSON output validated against a schema; each point carries the
  paragraph IDs that support it.

### 3.3 Equations

- Candidates are display equations only. Rank by: has a label, number of
  `\ref`/`\eqref` mentions, appears in a definition/theorem/method section,
  position, and whether it is cited in the abstract-level summary.
- Explain each selected equation from its surrounding paragraph: what it
  states and what each symbol means.
- Render in the browser with KaTeX/MathJax. This removes server-side
  `pdflatex`, ImageMagick and about a gigabyte of TeX Live from the image, and
  closes the untrusted-LaTeX compilation risk.

### 3.4 Verification

- Check every summary sentence against its cited paragraphs with an
  entailment/faithfulness scorer; drop or flag unsupported sentences.
- Expose a real confidence value from that score and remove the constant gauge.

### 3.5 Serving

- Parsing plus summarizing takes tens of seconds, so the API becomes
  asynchronous: `POST /papers` returns a job ID, `GET /papers/{id}` returns
  status and result. Start with a simple worker and move to Redis + a task
  queue when needed.
- Cache by content hash / arXiv ID + pipeline version so a paper is processed
  once.
- Postgres (SQLite for local dev) for papers, summaries and feedback, with
  feedback tied to the exact summary and pipeline version it rated.
- Upload limits, content-type checks, timeouts and retries on outbound calls,
  API key auth and rate limiting, restricted CORS, structured logs.
- Config through environment variables (`pydantic-settings`); no URLs, paths
  or secrets in code.

## 4. Data

Local data lives outside the repository and stays there. The code finds it
through `SUMMARIQ_DATA_DIR`.

| Folder | Contents | Size |
|---|---|---|
| `Training_pdf/` | 361 arXiv PDFs | ~707 MB |
| `Traning_latex_files/` | 59 arXiv source directories (multi-file LaTeX) | ~69 MB |
| `Test_pdf/` | 9 mixed `.pdf` / `.tex` files | ~1.6 MB |

Facts that shape how it can be used:

- The PDF set and the LaTeX set share **no** arXiv IDs.
- The collection is small and skewed towards algebraic geometry.
- There are no reference summaries other than each paper's own abstract.

So this data is not a training set for a summarizer. It is the right raw
material for an **evaluation set**, which the project currently lacks:

1. **Pair it up.** For every arXiv ID, fetch the missing counterpart so each
   paper has both PDF and LaTeX source (extend `src/utils/load_data.py`).
   LaTeX then acts as ground truth for the PDF parser: section titles, section
   text and equations can be scored automatically.
2. **Broaden it.** Add ~40 papers per category across cs.LG, cs.CV, cs.CL,
   stat.ML, physics and math so results are not specific to one field.
3. **Freeze splits.** `dev` for iteration and `test` touched only for reported
   numbers. Commit a manifest (arXiv ID, version, checksum, category, split) —
   never the files — so anyone can rebuild the set with one script.
4. **Golden subset.** 30–50 papers with a hand-checked summary rubric and
   hand-picked key equations, for the metrics that cannot be automated.

For fine-tuning the seq2seq baseline, keep using `ccdv/arxiv-summarization`.

## 5. Evaluation

A single command (`python -m summariq.eval ...`) produces one report per
pipeline version.

| Stage | Metric | Reference |
|---|---|---|
| PDF parsing | section-title F1, text similarity per section | paired LaTeX |
| Equation extraction | recall of display equations, normalized edit distance | paired LaTeX |
| Equation ranking | precision@5 | golden subset |
| Summary content | ROUGE-L, BERTScore vs abstract | abstract |
| Summary faithfulness | share of sentences supported by cited passages | source paper |
| Summary usefulness | 1–5 rubric: coverage, correctness, clarity | golden subset |
| System | p50/p95 latency per stage, cost per paper, failure rate | — |

Results are reported per arXiv category and per paper length. That slice
analysis replaces the current fairness notebook with something that actually
describes this system. A small smoke subset runs in CI to catch regressions.

## 6. Repository layout (target)

```
summariq/
  config.py            settings from environment
  schema.py            Paper, Section, Equation, Summary
  ingest/              router.py, arxiv.py, latex/, pdf/
  summarize/           base.py, llm.py, seq2seq.py, pipeline.py, prompts/
  equations/           rank.py, explain.py
  verify/              faithfulness.py
  eval/                datasets.py, metrics.py, run.py
  api/                 main.py, routes/, jobs.py, storage.py, metrics.py
frontend/              the page
scripts/               fetch_arxiv.py, build_manifest.py
tests/                 unit + fixtures (a few tiny .tex / .pdf samples)
deploy/                Dockerfile, docker-compose.yml, prometheus/, grafana/
data/                  manifest only; real data is git-ignored
notebooks/             experiments only, no outputs or secrets committed
docs/                  report, poster, architecture
pyproject.toml         one pinned dependency source, ruff + pytest config
```

## 7. Roadmap

Each phase ends with something that runs. A small public version ships early, and
evaluation then guides the improvements.

**Phase 1 — Cleanup and PDF input (done)**
- PDF upload with OCR for scanned pages; one `/summarize` endpoint.
- One summarizer with remote and local backends; settings from the environment.
- Upload checks, timeouts, sandboxed LaTeX rendering, tests and CI.
- Fixed alerts and dashboard queries; secret removed from the notebook.

Sections 2.1 to 2.4 describe the project before this phase.

**Phase 2 — Small public version**
- [x] arXiv link or ID as input, using the LaTeX source when it exists.
- [x] LLM backend with structured output; T5-small stays as the baseline.
- [x] Results cached per paper; daily limit on new papers.
- [x] Equations rendered in the browser instead of with `pdflatex`.
- [x] Limits on hostile archives and macros; text that readers cannot see is not
  sent to the model; CI scans new commits for secrets.
- [x] Papers are read in a separate process with a time limit, one at a time.
- [x] Check summaries from a real model on a few known papers: Attention, LoRA, Adam and the
  ATLAS Higgs paper, with Gemini 3.5 Flash-Lite. The riskiest claims were compared with the
  cited passages by hand, not every sentence. This led to fixes for damaged formulas, busy
  models, section names and missing limitations.
- [x] Ready to deploy: one container with a public page and an internal API, a limit per visitor
  that stores no addresses, example results that open at once, and `docs/DEPLOY.md`.
- [ ] Deploy to a public URL.
- *Done when:* a stranger can paste an arXiv link on a public URL and get a summary.

**Equation Diff — current focus, before deployment**

Paste two related arXiv links and see how the math changed, with evidence. Every
symbol match must point to a sentence in the paper; otherwise the answer is
"not sure". Version 1 covers optimizer papers only.
- [x] Symbol table: each symbol, its meaning and the sentence that defines it
  (`python -m src.symbols 1711.05101`). Checked by hand for Adam and AdamW.
- [x] Symbol matching: same, different, new, gone or not sure
  (`python -m src.matching 1412.6980 1711.05101`). Catches that λ is a decay of β1
  in Adam and the weight decay in AdamW.
- [x] Update equations as evidence, for papers that never say in words what m or β1
  is (`src/equations.py`). Text after the references is read too, for this only.
- [x] Equation diff in one notation (`python -m src.equation_diff 1412.6980 1711.05101`).
  For Adam and AdamW: the extra term is −ηλθ, the extra factor is η, the rest is the same.
- [x] Number check (`src/number_check.py`): both rules, as read from the papers, run on
  the same gradients. It finds by itself that Adam and AdamW agree when λ = 0 and η = 1.
- [x] Page with two link boxes and one result: the "Compare equations" tab, on
  `POST /compare-arxiv`. Uses no language model, so it needs no API key.
- [x] Answer key for the score, written by hand from the papers
  (`evaluation/ANSWER_KEY.md`): 14 questions and the symbols of each of the 7 papers.
- [x] Score of SummarIQ on the 21 pairs (`python -m evaluation.score`): 121 of 121
  differences found, none wrong; 173 of 173 "same" right; 139 of 139 symbols. These seven
  papers were used during development, so this shows that nothing is broken, not how well
  it does on others (see the unseen papers below).
- [ ] Score of a chatbot on the same 21 pairs.
- [x] No wrong claims about papers it was not built on. The seven above were used during
  development, so their score says nothing about others. Three sets of six unseen papers
  were compared with Adam and judged by reading; the first two led to fixes, the last did not.

  | Set | Read well | Refused | Wrong claims |
  |---|---|---|---|
  | 1, before the fixes: Sophia, AdaBound, Adan, AdaShift, Adafactor, AdamP | 1 | 1 | 4 |
  | 2: AdaMod, MADGRAD, QHAdam, NovoGrad, AdaHessian, ADOPT | 2 | 3 | 1 |
  | 3, after all fixes: Apollo, Adai, CAME, Prodigy, LARS, Amos | 2 | 4 | 0 |
- [x] Read more papers: a layer index (`g^l`), a formula typed in parts, `g ∈ ∂f`, an update
  in two parts, an algorithm in one block of equations, and a step before the gradient.
  Of 12 papers refused before, 5 are read now: NovoGrad, LARS, CAME, Prodigy, NosAdam.
  Two more sets of ten unseen papers, each run once and judged by reading:

  | Set | Read well | Refused | Wrong claims |
  |---|---|---|---|
  | 5: EAdam, AngularGrad, AdaInject, PNM, Ranger21, Schedule-Free, AdEMAMix, MARS, SOAP, D-Adaptation | 1 | 5 | 4 |
  | 6, after fixing those: LaProp, SM3, AggMo, Demon, Gradient Centralization, Fromage, Nero, Shampoo, Adam+, Grams | 1 | 9 | 0 |

  The four wrong ones took a cited method for the paper's own, or used words and equations
  from elsewhere in the paper. Two of them were wrong before this work too.
- [x] Number check for more pairs. A projection counts as changing nothing, a symbol that
  nothing proves the same counts as the same, and the result says so. The search also tries
  1/2 for a power and the symbols of the other paper. Between Adam and the 27 other papers
  it now runs for 9 instead of 2; of 462 ordered pairs of 22 papers, for 77 instead of 8. It
  finds that Padam is AMSGrad for p = 1/2 and that AdaMod is Adam for β3 = 0. Refused on
  purpose: matrices, if/else, functions left open, first values, steps used before they are
  computed. This work also fixed three misreadings: a cube root, `x_0`, and `Π_F(x)`.
- [x] The page says what works: pairs to try with one click, a list of the 28 papers that can
  be read, and for a refused paper the reason. Refusals are saved like results, and new
  comparisons have a daily limit (`SUMMARIQ_COMPARE_LIMIT`), for all visitors together.
- [ ] Most unseen papers are still refused (9 of the last 10). Common reasons: several versions side by side, steps told in words, a gradient that
  is never written as ∇f, and time written as a power (`g^t`).
- [x] Time indices: α or α_t, β1 or β1t, and g_t or g_{t−n} in AdaShift, are told apart.
  A fourth set of unseen papers (Padam, NosAdam, SWATS, AdaX, diffGrad, ACProp) had three
  read and three refused. All claims about indices were right, but β1 and β2 of AdaX were
  compared by their names, "moment parameter", which gave a wrong reason and, for β1, a
  wrong result. That is fixed since.
- [x] Symbols that no text explains are matched when both papers compute them with the same
  equation, and are "not sure" when that equation has another unexplained symbol. Before,
  19 papers compared with themselves showed such steps as "gone" and "new". Between
  different papers this never happened: the results of all 342 ordered pairs are unchanged.

Adam has no LaTeX on arXiv, only a wrapped PDF. Its update lines are rebuilt from the
position of each character (`src/extractor/pdf_math.py`), for TeX's own math fonts only.
The AdaBelief source is 40 MB, nearly all figures; these are dropped while downloading.
When a paper also prints the algorithm of a baseline, the caption that has the name in
the title shows which one is its own. If that does not settle it, there is no result.

**Phase 3 — Trust**
- [x] A new page in `frontend/` replaces Gradio. `deployment/web.py` decides what the public can
  reach, and sets the address of each visitor itself.
- [x] Each summary point links to its source passage; missing sources and
  numbers are flagged.
- [ ] Equation X-ray: click a symbol to see its meaning and where it was defined.
- [ ] Evaluation set (section 4) and a score table against the T5 baseline.

**Phase 4 — Equations from PDFs**
- Only the first line of a long section heading is kept in PDFs.
- Done: the language model copies equations from images of the pages. It needs no extra
  memory on the host, but can make mistakes.
- Benchmark this and formula-aware PDF parsers on the paired set.

**Phase 5 — Growth**
- Done: any two papers side by side, from their two summaries, when their equations cannot be
  lined up. Tried on three pairs: geometry (two IEEE PDFs), language models, and physics with
  mathematics. Not measured yet.
- Beginner / student / expert levels, stored feedback, export.

## 8. Decisions still open

- Hosted LLM versus self-hosted model as the default backend (cost, privacy,
  quality). The interface in 3.2 keeps this reversible.
- Which PDF parser — decided by the Phase 2 benchmark and licence check.
- Whether the iOS prototype stays in scope; a web UI reaches users sooner.
