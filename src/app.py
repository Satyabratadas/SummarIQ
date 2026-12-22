import hashlib
import logging
import os
import tempfile
import time
from functools import lru_cache

from fastapi import FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from pydantic import BaseModel, Field

from src import arxiv_client, config, storage
from src.arxiv_client import ArxivError
from src.extractor.latex_extractor import LatexError, LatexExtractor, merge_project
from src.extractor.pdf_extractor import PdfError, PdfExtractor
from src.models.errors import ModelUnavailable
from src.models.summarizer import create_summarizer

logger = logging.getLogger("summariq")

app = FastAPI(
    title="SummarIQ API",
    version="1.0",
    description="Summarization of scientific papers from arXiv, LaTeX or PDF."
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.middleware("http")
async def prometheus_metrics(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)

    # Route path, not the raw URL, so random URLs cannot create endless series.
    route = request.scope.get("route")
    endpoint = route.path if route else "unmatched"
    REQUEST_LATENCY.labels(endpoint=endpoint).observe(time.time() - start_time)
    PREDICTION_COUNTER.labels(
        method=request.method,
        endpoint=endpoint,
        http_status=str(response.status_code)
    ).inc()

    return response


class FeedbackModel(BaseModel):
    name: str | None = None
    rating: int = Field(ge=1, le=5)
    comments: str | None = None


class ArxivRequest(BaseModel):
    paper: str = Field(max_length=300, description="arXiv link or ID")


PREDICTION_COUNTER = Counter(
    "summariq_request_count",
    "Total number of requests to SummarIQ API",
    ["method", "endpoint", "http_status"]
)

REQUEST_LATENCY = Histogram(
    "summariq_request_latency_seconds",
    "Latency of SummarIQ API requests",
    ["endpoint"]
)


# FEEDBACK METRICS
FEEDBACK_COUNT = Counter(
    "summariq_feedback_total",
    "Total number of user feedback submissions"
)

FEEDBACK_RATING_HIST = Histogram(
    "summariq_feedback_rating",
    "Distribution of feedback ratings",
    buckets=[1, 2, 3, 4, 5]
)

LAST_FEEDBACK_RATING = Gauge(
    "summariq_feedback_latest_rating",
    "Most recent rating submitted by a user"
)

FEEDBACK_WITH_COMMENTS = Counter(
    "summariq_feedback_with_comments_total",
    "Total feedback entries containing comments"
)

FEEDBACK_NO_COMMENTS = Counter(
    "summariq_feedback_no_comments_total",
    "Total feedback entries without comments"
)


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


# Created on first use, so the API starts even when no model is configured.
get_summarizer = lru_cache(maxsize=1)(create_summarizer)

# Part of the cache key: raise it when a change should refresh old summaries.
PIPELINE_VERSION = "2"

EXTRACTORS = {".tex": LatexExtractor(), ".pdf": PdfExtractor()}


@app.post("/feedback")
def feedback_endpoint(fb: FeedbackModel):
    storage.save_feedback(fb.name, fb.rating, fb.comments)

    # Update Prometheus metrics
    FEEDBACK_COUNT.inc()
    FEEDBACK_RATING_HIST.observe(fb.rating)
    LAST_FEEDBACK_RATING.set(fb.rating)

    if fb.comments and fb.comments.strip():
        FEEDBACK_WITH_COMMENTS.inc()
    else:
        FEEDBACK_NO_COMMENTS.inc()

    return {"status": "ok", "msg": "Feedback recorded"}


# Plain "def": the work is blocking, so FastAPI runs it in a thread and the
# server keeps answering other requests.
@app.post("/summarize")
def summarize(file: UploadFile = File(...)):
    """Summarize an uploaded .tex or .pdf paper."""
    name = os.path.basename(file.filename or "")
    suffix = os.path.splitext(name)[1].lower()
    if suffix not in EXTRACTORS:
        raise HTTPException(415, "Please upload a .tex or .pdf file.")

    limit = config.MAX_UPLOAD_MB * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"The file is larger than {config.MAX_UPLOAD_MB} MB.")

    return _summarize_cached(
        hashlib.sha256(data).hexdigest() + suffix,
        lambda: _extract(data, suffix, name),
    )


# Old name, kept so existing clients keep working.
app.post("/summarize-latex", include_in_schema=False)(summarize)


@app.post("/summarize-arxiv")
def summarize_arxiv(request: ArxivRequest):
    """Summarize an arXiv paper, from its LaTeX source when there is one."""
    try:
        meta = arxiv_client.fetch_metadata(arxiv_client.parse_id(request.paper))
    except ArxivError as e:
        raise HTTPException(422, str(e)) from e
    return _summarize_cached("arxiv:" + meta.id, lambda: _extract_arxiv(meta))


def _summarize_cached(source_key, extract):
    try:
        summarizer = get_summarizer()
        key = f"{PIPELINE_VERSION}|{summarizer.name}|{source_key}"
        if cached := storage.get_summary(key):
            return cached

        paper = extract()
        if not storage.take_daily_slot():
            raise HTTPException(
                429, "Today's limit for new papers is reached. Please come back tomorrow."
            )
        result = summarizer.summarize(paper)
    except (PdfError, LatexError, ArxivError) as e:
        raise HTTPException(422, str(e)) from e
    except ModelUnavailable as e:
        logger.exception("Model unavailable")
        raise HTTPException(503, str(e)) from e

    result["source_type"] = paper["source_type"]
    result["source_url"] = paper.get("source_url")
    result["ocr_pages"] = paper.get("ocr_pages", [])
    storage.save_summary(key, result)
    return result


def _extract(data, suffix, name):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "paper" + suffix)
        with open(path, "wb") as f:
            f.write(data)
        paper = EXTRACTORS[suffix].extract_sections_from_file(path, name)
    return paper | {"source_type": suffix[1:]}


def _extract_arxiv(meta):
    paper = None
    if files := arxiv_client.fetch_source(meta.id):
        try:
            document = merge_project(files)
            paper = EXTRACTORS[".tex"].extract(document, meta.id) | {"source_type": "tex"}
        except LatexError:
            logger.info("Unusable LaTeX for %s, using the PDF", meta.id)
    if paper is None:
        paper = _extract(arxiv_client.fetch_pdf(meta.id), ".pdf", meta.id)
    return paper | {
        "title": meta.title,
        "authors": meta.authors,
        "abstract_latex": meta.abstract,
        "source_url": meta.url,
    }


@app.get("/")
def home():
    return {"status": "OK", "message": "SummarIQ API is running!"}
