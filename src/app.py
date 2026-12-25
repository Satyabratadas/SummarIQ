import hashlib
import logging
import os
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from urllib.parse import urlsplit

from fastapi import FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from pydantic import BaseModel, Field

from src import arxiv_client, config, countries, examples, parsing, reviews, storage, visitors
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


@app.exception_handler(storage.Unavailable)
def database_unavailable(request: Request, e: storage.Unavailable):
    return JSONResponse({"detail": str(e)}, 503)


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


def _has_summarizer():
    return bool(config.CHOSEN_BACKEND or config.LLM_API_KEY or config.MODEL_URL)


NOT_HERE = "is not available in your country yet, because of the terms of the AI service."


def _refuse_blocked(http, what):
    """Before anything is read, and also for saved results, as a model made them."""
    if countries.blocked(_visitor(http)):
        raise HTTPException(403, f"{what} {NOT_HERE}")


@app.get("/settings")
def settings(http: Request):
    """What the page needs to know."""
    blocked = countries.blocked(_visitor(http))
    llm = config.CHOSEN_BACKEND == "llm" or bool(not config.CHOSEN_BACKEND and config.LLM_API_KEY)
    return {
        "summarizer": _has_summarizer() and not blocked,
        "country_blocked": _has_summarizer() and blocked,
        # For the credit to DB-IP, which its license asks for.
        "checks_country": config.LLM_FREE_PLAN,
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
    _refuse_blocked(http, "Summarizing papers")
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
    _refuse_blocked(http, "Summarizing papers")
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


@dataclass
class Side:
    """One of the two papers of a comparison."""
    key: str  # its name in the cache
    read: Callable[[], dict]
    about: dict  # what the reader is told


@app.post("/compare-arxiv")
def compare_arxiv(request: CompareRequest, http: Request):
    """Compare two arXiv papers.

    For two papers about optimizers: how the update rule changed, without a language model.
    For all others: "kind" is "overview", with the "reason" and the two "summaries".
    """
    try:
        ids = [arxiv_client.parse_id(link) for link in (request.first, request.second)]
        if len(set(map(arxiv_client.without_version, ids))) == 1:
            raise HTTPException(422, "Please choose two different papers.")
        if example := examples.find(*ids, COMPARE_VERSION):
            return example
        metas = [_metadata(i, date.today()) for i in ids]
    except ArxivError as e:
        raise HTTPException(422, str(e)) from e
    key = "|".join(("compare", COMPARE_VERSION, *(m.id for m in metas)))
    return _compare_cached(key, [_arxiv_side(m) for m in metas], _visitor(http))


def _arxiv_side(meta):
    return Side(
        "arxiv:" + meta.id, lambda: parsing.read_arxiv(meta),
        {"title": meta.title, "url": meta.url},
    )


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
    from images of its pages. The answer is the same as from /compare-arxiv.
    """
    sides = []
    try:
        for link, file in ((first, first_file), (second, second_file)):
            if file:
                data, suffix, name = _read_upload(file)
                sides.append(Side(
                    hashlib.sha256(data).hexdigest() + suffix,
                    lambda d=data, s=suffix, n=name: parsing.read_file(d, s, n),
                    {"url": None, "file": name, "by_model": suffix == ".pdf"},
                ))
            else:
                side = _arxiv_side(_metadata(arxiv_client.parse_id(link), date.today()))
                side.about["by_model"] = False
                sides.append(side)
    except ArxivError as e:
        raise HTTPException(422, str(e)) from e
    if sides[0].key == sides[1].key:
        raise HTTPException(422, "Please choose two different papers.")

    model = None
    if any(side.about["by_model"] for side in sides):
        _refuse_blocked(http, "Comparing PDF files")
        try:
            model = get_summarizer()
        except ModelUnavailable as e:
            logger.exception("Model unavailable")
            raise HTTPException(503, str(e)) from e
    key = "|".join(("compare-files", COMPARE_VERSION, model.name if model else "",
                    *(side.key for side in sides)))
    return _compare_cached(key, sides, _visitor(http), model)


def _compare_cached(key, sides, visitor, model=None):
    """Compare the equations step by step, or else show both papers next to each other."""
    papers = {}
    counted = set()  # the papers that took a slot of DAILY_LIMIT
    try:
        result = storage.get_summary(key)
        if not result:
            def read():
                return {i: side.read() for i, side in enumerate(sides)}

            with _count_visit(visitor):
                if any("file" in side.about for side in sides):
                    papers = read()  # before the shared slot, as a file is often unreadable
                # A PDF costs a request to the model, so it counts like a summary.
                counted = {i for i, side in enumerate(sides) if side.about.get("by_model")}
                limit, kind = (
                    (config.DAILY_LIMIT, "") if counted else (config.COMPARE_LIMIT, " compare")
                )
                if not all(storage.take_daily_slot(limit, kind) for _ in counted or [0]):
                    raise HTTPException(429, (
                        "Today's limit for new comparisons is reached. Pairs that were compared "
                        "before still work. Please come back tomorrow for new ones."
                    ))
            papers = papers or read()
            result, lasting = _step_by_step(list(papers.values()), sides, model)
            if lasting:
                storage.save_summary(key, result)
        if "refused" not in result:
            return result
        if not _has_summarizer():
            raise HTTPException(result.get("status", 422), result["refused"])
        if countries.blocked(visitor):
            raise HTTPException(403, (
                f"{result['refused']}\n\nShowing any two papers side by side {NOT_HERE}"
            ))
        return _side_by_side(result["refused"], sides, visitor, papers, counted)
    except (ParseError, ArxivError) as e:
        raise HTTPException(422, str(e)) from e
    except ParserBusy as e:
        raise HTTPException(503, str(e)) from e
    except ModelUnavailable as e:
        logger.exception("Model unavailable")
        raise HTTPException(503, str(e)) from e


def _step_by_step(papers, sides, model):
    """Return (the comparison or {"refused": reason}, whether it stays the same)."""
    abouts = []
    for paper, side in zip(papers, sides, strict=True):
        if side.about.get("by_model"):
            if refused := _read_equations(model, paper):
                return {"refused": refused, "status": 503}, False
        abouts.append({"title": paper["title"] or side.about.get("file"), **side.about})
    try:
        return _compared(papers, abouts), True
    except NoUpdateRule as e:
        return {"refused": str(e)}, True
    except ParseError:  # too slow, or a crash
        return {"refused": "The equations of these two papers could not be compared."}, False


def _read_equations(model, paper):
    """Read the equations of a PDF. Returns why that did not work, or None."""
    if not hasattr(model, "add_page_equations"):
        return (
            "Comparing the equations of a PDF needs a language model that can read images. "
            "Upload the LaTeX file, or use an arXiv link."
        )
    return {
        "unsupported": (
            "The connected language model cannot read page images, so the equations of a PDF "
            "cannot be compared. Upload the LaTeX file, or use an arXiv link."
        ),
        "failed": "The equations of the PDF could not be read this time. Please try again.",
    }.get(model.add_page_equations(paper))


def _side_by_side(reason, sides, visitor, papers, counted):
    """The summaries of both papers. Those that were made before are used again.

    `papers` are the ones that were just read for this request, by their place.
    """
    summarizer = get_summarizer()
    keys = [_summary_key(summarizer, side.key) for side in sides]
    summaries = [storage.get_summary(key) for key in keys]
    new = [i for i, summary in enumerate(summaries) if not summary]
    if new:
        # A visitor pays for each new paper. The try to compare them was already one.
        with _count_visit(visitor, len(new) - bool(papers)):
            papers = papers or {i: sides[i].read() for i in new}
            _take_paper_slots(len(set(new) - counted))
        # At the same time, because each one takes a while.
        with ThreadPoolExecutor(len(new)) as pool:
            made = pool.map(lambda i: _summarize(summarizer, keys[i], papers[i]), new)
            for i, summary in zip(new, made, strict=True):
                summaries[i] = summary
    return {
        "kind": "overview",
        "reason": reason,
        "papers": [
            {
                **side.about,
                "title": side.about.get("title") or summary["title"] or side.about.get("file"),
                "source_type": summary["source_type"],
            }
            for side, summary in zip(sides, summaries, strict=True)
        ],
        "summaries": summaries,
    }


def _visitor(http):
    return http.headers.get(visitors.HEADER) or http.client.host


def _take_paper_slots(count):
    for _ in range(count):
        if not storage.take_daily_slot(config.DAILY_LIMIT):
            raise HTTPException(
                429, "Today's limit for new papers is reached. Please come back tomorrow."
            )


@contextmanager
def _count_visit(visitor, count=1):
    """Count new papers or comparisons, but not when it stops before the shared limit.

    The block ends when a slot of the shared daily limit is taken. A failure after that
    counts, or one visitor could retry until the limit is used up for everyone. A paper
    that ran into the time limit counts too, because it kept the server busy.

    Counted first, so that many requests at once cannot pass the limit.
    """
    for taken in range(count):
        if not visitors.take_slot(visitor):
            for _ in range(taken):
                visitors.give_back(visitor)
            raise HTTPException(429, (
                f"You have reached today's limit of {config.VISITOR_LIMIT} new papers or "
                "comparisons. Results that were already made still work."
            ))
    try:
        yield
    except TooSlow:
        raise
    except Exception:
        for _ in range(count):
            visitors.give_back(visitor)
        raise


def _summarize_cached(source_key, extract, visitor):
    try:
        summarizer = get_summarizer()
        key = _summary_key(summarizer, source_key)
        if cached := storage.get_summary(key):
            return cached

        with _count_visit(visitor):
            paper = extract()
            _take_paper_slots(1)
        return _summarize(summarizer, key, paper)
    except (ParseError, ArxivError) as e:
        raise HTTPException(422, str(e)) from e
    except ParserBusy as e:
        raise HTTPException(503, str(e)) from e
    except ModelUnavailable as e:
        logger.exception("Model unavailable")
        raise HTTPException(503, str(e)) from e


def _summary_key(summarizer, source_key):
    return f"{PIPELINE_VERSION}|{summarizer.name}|{source_key}"


def _summarize(summarizer, key, paper):
    result = summarizer.summarize(paper)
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
