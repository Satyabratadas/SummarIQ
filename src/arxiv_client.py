"""Fetch a paper from arXiv: metadata plus LaTeX source, or the PDF without it."""
import gzip
import io
import itertools
import re
import tarfile
import threading
import time
import xml.etree.ElementTree as ET
import zlib
from dataclasses import dataclass

import requests

from src import config

BASE = "https://export.arxiv.org"
HEADERS = {"User-Agent": "SummarIQ/1.0"}
MIN_INTERVAL = 3.0  # arXiv asks for at most one request every three seconds
# Sources are mostly figures, which are skipped while reading and never stored.
MAX_SOURCE = 100 * 1024 * 1024
MAX_UNPACKED = 150 * 1024 * 1024
MAX_TEXT = 50 * 1024 * 1024
MAX_SECONDS = 60  # for one download
SOURCE_TYPES = (".tex", ".sty", ".cls")
ATOM = {"a": "http://www.w3.org/2005/Atom"}

# The page has the same rule, in frontend/src/lib/api.ts.
ARXIV_ID = re.compile(
    r"(?:^|arxiv\.org/(?:abs|pdf|html|e-print|src)/|arxiv:\s*|10\.48550/arxiv\.)"
    r"(\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?/\d{7})(v\d+)?"
    r"(?:\.pdf)?/?(?:[?#].*|\s*\[[\w.-]+\])?$",
    re.IGNORECASE,
)

_lock = threading.Lock()
_last_request = 0.0


class ArxivError(ValueError):
    """The paper cannot be fetched; the message is safe to show to the user."""


class TooLarge(Exception):
    pass


class _Limited(io.RawIOBase):
    """Read `chunks` like a file, up to a size and a time."""

    def __init__(self, chunks, size):
        self._chunks, self._left, self._rest = iter(chunks), size, b""
        self._end = time.monotonic() + MAX_SECONDS

    def readable(self):
        return True

    def readinto(self, buffer):
        if not self._rest:
            self._rest = next(self._chunks, b"")
            self._left -= len(self._rest)
            if self._left < 0:
                raise TooLarge
            if time.monotonic() > self._end:
                raise requests.Timeout("The download takes too long.")
        size = min(len(buffer), len(self._rest))
        buffer[:size], self._rest = self._rest[:size], self._rest[size:]
        return size


@dataclass
class ArxivPaper:
    id: str  # with version, e.g. 2510.08387v1
    title: str
    authors: list[str]
    abstract: str

    @property
    def url(self):
        return f"https://arxiv.org/abs/{self.id}"


def parse_id(text):
    match = ARXIV_ID.search(text.strip())
    if not match:
        raise ArxivError("That does not look like an arXiv link or ID.")
    return match[1] + (match[2] or "").lower()


def without_version(arxiv_id):
    return re.sub(r"v\d+$", "", arxiv_id)


def _get(url, limit=None, read=io.BufferedReader.read, **params):
    """Return read(body), or None for 404. One request at a time, spaced out."""
    global _last_request
    limit = limit or config.MAX_UPLOAD_MB * 1024 * 1024
    with _lock:
        time.sleep(max(0.0, _last_request + MIN_INTERVAL - time.monotonic()))
        try:
            with requests.get(
                url, params=params, headers=HEADERS, timeout=30, stream=True
            ) as res:
                if res.status_code == 404:
                    return None
                res.raise_for_status()
                return read(io.BufferedReader(_Limited(res.iter_content(65536), limit)))
        except TooLarge as e:
            raise ArxivError(
                f"This paper is larger than {limit // 1024 // 1024} MB."
            ) from e
        except requests.RequestException as e:
            raise ArxivError("arXiv is not responding. Please try again.") from e
        finally:
            _last_request = time.monotonic()


def fetch_metadata(arxiv_id):
    data = _get(f"{BASE}/api/query", id_list=arxiv_id)
    if data is None:
        raise ArxivError(f"arXiv has no paper {arxiv_id}.")
    try:
        entry = ET.fromstring(data).find("a:entry", ATOM)
    except ET.ParseError as e:
        raise ArxivError("arXiv sent an unexpected answer.") from e

    def text(node, path):
        return " ".join((node.findtext(path, "", ATOM) or "").split())

    found = ARXIV_ID.search(text(entry, "a:id")) if entry is not None else None
    if not found:
        raise ArxivError(f"arXiv has no paper {arxiv_id}.")
    return ArxivPaper(
        id=found[1] + (found[2] or ""),
        title=text(entry, "a:title"),
        authors=[text(a, "a:name") for a in entry.findall("a:author", ATOM)],
        abstract=text(entry, "a:summary"),
    )


def fetch_source(arxiv_id):
    """Return {path: text}, or None when there is no usable source, only a PDF."""
    return _get(f"{BASE}/e-print/{arxiv_id}", limit=MAX_SOURCE, read=unpack)


def fetch_pdf(arxiv_id):
    data = _get(f"{BASE}/pdf/{arxiv_id}")
    if not data:
        raise ArxivError(f"arXiv has no PDF for {arxiv_id}.")
    return data


def unpack(stream):
    """Read an e-print as it arrives: a PDF, a gzipped .tex file or a gzipped tar."""
    try:
        if stream.peek(4).startswith(b"\x1f\x8b"):
            unzipped = gzip.GzipFile(fileobj=stream)
            chunks = iter(lambda: unzipped.read(65536), b"")
            stream = io.BufferedReader(_Limited(chunks, MAX_UNPACKED))
        if stream.peek(4).startswith(b"%PDF"):
            return None
        files = _text_files(stream)
    except (TooLarge, tarfile.TarError):
        return None
    except requests.RequestException:  # also an OSError, but not the file's fault
        raise
    except (OSError, EOFError, zlib.error) as e:
        raise ArxivError("The source of this paper is damaged.") from e
    return files if any("\\begin{document}" in t for t in files.values()) else None


def _text_files(stream):
    head = stream.read(tarfile.BLOCKSIZE)
    rest = iter(lambda: stream.read(65536), b"")
    whole = io.BufferedReader(_Limited(itertools.chain([head], rest), MAX_UNPACKED))
    try:
        tarfile.TarInfo.frombuf(head, "utf-8", "surrogateescape")
    except tarfile.HeaderError:  # a single file
        data = whole.read(MAX_TEXT + 1)
        if len(data) > MAX_TEXT:
            raise TooLarge from None
        return {"main.tex": _decode(data)}

    files, size = {}, 0
    with tarfile.open(fileobj=whole, mode="r|") as tar:
        for m in tar:
            # Sparse files can claim gigabytes while storing a few bytes.
            if (not m.isfile() or m.issparse()
                    or not m.name.lower().endswith(SOURCE_TYPES)):
                continue
            size += m.size
            if size > MAX_TEXT:
                raise TooLarge
            files[m.name] = _decode(tar.extractfile(m).read())
    return files


def _decode(data):
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1")
