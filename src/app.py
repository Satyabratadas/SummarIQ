import hashlib
import logging
import os
import time
from contextlib import contextmanager
from datetime import date
from functools import lru_cache
from urllib.parse import urlsplit

from fastapi import FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from pydantic import BaseModel, Field

from src import arxiv_client, config, examples, parsing, reviews, storage, visitors
from src.arxiv_client import ArxivError
from src.equation_diff import NoUpdateRule, compare_papers
from src.models.errors import ModelUnavailable
from src.models.summarizer import create_summarizer
from src.parsing import ParseError, ParserBusy, TooSlow

logger = logging.getLogger("summariq")

GOOGLE = "generativelanguage.googleapis.com"  # the API of Gemini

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
    try:
        response = await call_next(request)
    except Exception:  # the server answers it with a 500 after this
        _record(request, start_time, 500)
        raise
    _record(request, start_time, response.status_code)
    return response


def _record(request, start_time, status):
    # Route path, not the raw URL, so random URLs cannot create endless series.
    route = request.scope.get("route")
    endpoint = route.path if route else "unmatched"
    REQUEST_LATENCY.labels(endpoint=endpoint).observe(time.time() - start_time)
    PREDICTION_COUNTER.labels(
        method=request.method,
        endpoint=endpoint,
        http_status=str(status)
    ).inc()


class FeedbackModel(BaseModel):
    name: str | None = Field(None, max_length=config.MAX_NAME)
    rating: int = Field(ge=1, le=5)
    comments: str | None = Field(None, max_length=config.MAX_COMMENTS)
    paper: str | None = Field(
        None, max_length=100, pattern=r"^(upload|[\w./-]+(,[\w./-]+)?)$",
        description='What it is about: an arXiv ID, two with a comma between them, or "upload"',
    )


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


@app.get("/settings")
def settings():
    """What the page needs to know."""
    llm = config.CHOSEN_BACKEND == "llm" or bool(not config.CHOSEN_BACKEND and config.LLM_API_KEY)
    return {
        "summarizer": bool(config.CHOSEN_BACKEND or config.LLM_API_KEY or config.MODEL_URL),
        "feedback_url": config.FEEDBACK_URL,
        "max_upload_mb": config.MAX_UPLOAD_MB,
        # For the privacy note.
        "uses_google": llm and urlsplit(config.LLM_URL).hostname == GOOGLE,
    }


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


# Created on first use, so the API starts even when no model is configured.
get_summarizer = lru_cache(maxsize=1)(create_summarizer)

# Part of the cache key: raise it when a change should refresh old summaries.
PIPELINE_VERSION = "19"


@app.post("/feedback")
def feedback_endpoint(fb: FeedbackModel, http: Request):
    if config.FEEDBACK_URL:
        raise HTTPException(404, f"Please send feedback here: {config.FEEDBACK_URL}")
    visitor = _visitor(http)
    if not visitors.take_slot(visitor, config.FEEDBACK_LIMIT, " feedback"):
        raise HTTPException(429, "Thank you, you have sent enough feedback for today.")
    # Shows later whether a change of the code helped.
    version = fb.paper and (COMPARE_VERSION if "," in fb.paper else PIPELINE_VERSION)
    try:
        reviews.save(
            rating=fb.rating, comments=fb.comments or None, name=fb.name or None,
            paper=fb.paper, version=version,
        )
    except reviews.NotSaved as e:
        visitors.give_back(visitor, " feedback")
        raise HTTPException(503, str(e)) from e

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
def summarize(http: Request, file: UploadFile = File(...)):
    """Summarize an uploaded .tex or .pdf paper."""
    data, suffix, name = _read_upload(file)
    return _summarize_cached(
        hashlib.sha256(data).hexdigest() + suffix,
        lambda: parsing.read_file(data, suffix, name), _visitor(http),
    )


def _read_upload(file):
    """Return (data, suffix, name) of an uploaded paper."""
    name = os.path.basename(file.filename or "")
    suffix = os.path.splitext(name)[1].lower()
    if suffix not in (".tex", ".pdf"):
        raise HTTPException(415, "Please upload a .tex or .pdf file.")

    limit = config.MAX_UPLOAD_MB * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"The file is larger than {config.MAX_UPLOAD_MB} MB.")
    return data, suffix, name


# Old name, kept so existing clients keep working.
app.post("/summarize-latex", include_in_schema=False)(summarize)


@app.post("/summarize-arxiv")
def summarize_arxiv(request: ArxivRequest, http: Request):
    """Summarize an arXiv paper, from its LaTeX source when there is one."""
    try:
        meta = arxiv_client.fetch_metadata(arxiv_client.parse_id(request.paper))
    except ArxivError as e:
        raise HTTPException(422, str(e)) from e
    return _summarize_cached("arxiv:" + meta.id, lambda: parsing.read_arxiv(meta), _visitor(http))


class CompareRequest(BaseModel):
    first: str = Field(max_length=300, description="arXiv link or ID")
    second: str = Field(max_length=300, description="arXiv link or ID")


# Part of the cache key: raise it when a change should refresh old comparisons.
# Then also run `python -m src.examples`.
COMPARE_VERSION = "10"
COMPARE_TIMEOUT = 30


@lru_cache(maxsize=1000)
def _metadata(arxiv_id, day):
    """Asked once a day, so that a saved comparison does not wait for arXiv."""
    return arxiv_client.fetch_metadata(arxiv_id)


@app.post("/compare-arxiv")
def compare_arxiv(request: CompareRequest, http: Request):
    """Show how the update rule changed between two papers. Uses no language model."""
    try:
        ids = [arxiv_client.parse_id(link) for link in (request.first, request.second)]
        if len(set(map(arxiv_client.without_version, ids))) == 1:
            raise HTTPException(422, "Please choose two different papers.")
        if example := examples.find(*ids, COMPARE_VERSION):
            return example
        metas = [_metadata(i, date.today()) for i in ids]
        key = "|".join(("compare", COMPARE_VERSION, *(m.id for m in metas)))
        if cached := storage.get_summary(key):
            if "refused" in cached:
                raise HTTPException(422, cached["refused"])
            return cached

        with _count_visit(_visitor(http)):
            if not storage.take_daily_slot(config.COMPARE_LIMIT, " compare"):
                raise HTTPException(429, (
                    "Today's limit for new comparisons is reached. Pairs that were compared "
                    "before still work. Please come back tomorrow for new ones."
                ))
        result = _compare(metas)
    except NoUpdateRule as e:
        storage.save_summary(key, {"refused": str(e)})  # the answer stays the same
        raise HTTPException(422, str(e)) from e
    except (ParseError, ArxivError) as e:
        raise HTTPException(422, str(e)) from e
    except ParserBusy as e:
        raise HTTPException(503, str(e)) from e
    storage.save_summary(key, result)
    return result


def _compare(metas):
    papers = [parsing.read_arxiv(meta) for meta in metas]
    return _compared(papers, [{"title": m.title, "url": m.url} for m in metas])


def _compared(papers, about):
    papers = [{k: v for k, v in paper.items() if k != "page_images"} for paper in papers]
    # In a child process, because a paper can be built to take very long.
    result = parsing.run(compare_papers, *papers, timeout=COMPARE_TIMEOUT)
    result["papers"] = [
        {**a, "source_type": p["source_type"]} for a, p in zip(about, papers, strict=True)
    ]
    return result


@app.post("/compare-files")
def compare_files(
    http: Request,
    first: str = Form("", max_length=300), second: str = Form("", max_length=300),
    first_file: UploadFile | None = File(None), second_file: UploadFile | None = File(None),
):
    """Compare two papers, of which one or both are uploaded .tex or .pdf files.

    Each side is a file or an arXiv link. A language model copies the equations of a PDF
    from images of its pages. The comparison itself uses no model.
    """
    try:
        sides = []  # (name in the cache, how to read it, what the reader is told)
        for link, file in ((first, first_file), (second, second_file)):
            if file:
                data, suffix, name = _read_upload(file)
                sides.append((
                    hashlib.sha256(data).hexdigest() + suffix,
                    lambda d=data, s=suffix, n=name: parsing.read_file(d, s, n),
                    {"url": None, "file": name, "by_model": suffix == ".pdf"},
                ))
            else:
                meta = _metadata(arxiv_client.parse_id(link), date.today())
                sides.append((
                    "arxiv:" + meta.id,
                    lambda m=meta: parsing.read_arxiv(m),
                    {"url": meta.url, "title": meta.title, "by_model": False},
                ))
        if sides[0][0] == sides[1][0]:
            raise HTTPException(422, "Please choose two different papers.")

        pdfs = sum(about["by_model"] for _, _, about in sides)
        model = get_summarizer() if pdfs else None
        if pdfs and not hasattr(model, "add_page_equations"):
            raise HTTPException(503, (
                "Comparing a PDF needs a language model that can read images. "
                "Upload the LaTeX file, or use an arXiv link."
            ))
        key = "|".join(("compare-files", COMPARE_VERSION, model.name if model else "",
                        *(side[0] for side in sides)))
        if cached := storage.get_summary(key):
            return cached

        with _count_visit(_visitor(http)):
            papers = [read() for _, read, _ in sides]
            # A PDF costs a request to the model, so it counts like a summary.
            limit, kind = (config.DAILY_LIMIT, "") if pdfs else (config.COMPARE_LIMIT, " compare")
            if not all(storage.take_daily_slot(limit, kind) for _ in range(pdfs or 1)):
                raise HTTPException(429, (
                    "Today's limit for new comparisons is reached. Please come back tomorrow."
                ))
        for paper, (_, _, about) in zip(papers, sides, strict=True):
            if about["by_model"]:
                _read_equations(model, paper)
            about.setdefault("title", paper["title"] or about.get("file"))
        result = _compared(papers, [about for _, _, about in sides])
    except (NoUpdateRule, ParseError, ArxivError) as e:
        raise HTTPException(422, str(e)) from e
    except ParserBusy as e:
        raise HTTPException(503, str(e)) from e
    except ModelUnavailable as e:
        logger.exception("Model unavailable")
        raise HTTPException(503, str(e)) from e
    storage.save_summary(key, result)
    return result


def _read_equations(model, paper):
    status = model.add_page_equations(paper)
    if status == "unsupported":
        raise HTTPException(503, (
            "The connected language model cannot read page images, so a PDF cannot be "
            "compared. Upload the LaTeX file, or use an arXiv link."
        ))
    if status == "failed":
        raise HTTPException(503, "The equations of the PDF could not be read. Please try again.")


def _visitor(http):
    return http.headers.get(visitors.HEADER) or http.client.host


@contextmanager
def _count_visit(visitor):
    """Count one new paper or comparison, but not when it stops before the shared limit.

    The block ends when a slot of the shared daily limit is taken. A failure after that
    counts, or one visitor could retry until the limit is used up for everyone. A paper
    that ran into the time limit counts too, because it kept the server busy.

    Counted first, so that many requests at once cannot pass the limit.
    """
    if not visitors.take_slot(visitor):
        raise HTTPException(429, (
            f"You have reached today's limit of {config.VISITOR_LIMIT} new papers or "
            "comparisons. Results that were already made still work."
        ))
    try:
        yield
    except TooSlow:
        raise
    except Exception:
        visitors.give_back(visitor)
        raise


def _summarize_cached(source_key, extract, visitor):
    try:
        summarizer = get_summarizer()
        key = f"{PIPELINE_VERSION}|{summarizer.name}|{source_key}"
        if cached := storage.get_summary(key):
            return cached

        with _count_visit(visitor):
            paper = extract()
            if not storage.take_daily_slot(config.DAILY_LIMIT):
                raise HTTPException(
                    429, "Today's limit for new papers is reached. Please come back tomorrow."
                )
        result = summarizer.summarize(paper)
    except (ParseError, ArxivError) as e:
        raise HTTPException(422, str(e)) from e
    except ParserBusy as e:
        raise HTTPException(503, str(e)) from e
    except ModelUnavailable as e:
        logger.exception("Model unavailable")
        raise HTTPException(503, str(e)) from e

    result["source_type"] = paper["source_type"]
    result["source_url"] = paper.get("source_url")
    result["ocr_pages"] = paper.get("ocr_pages", [])
    # Not saved when the model was busy for the equations: the next try can get them.
    if result.get("page_equations") != "failed":
        storage.save_summary(key, result)
    return result


@app.get("/")
def home():
    return {"status": "OK", "message": "SummarIQ API is running!"}
