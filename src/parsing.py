"""Read papers in a separate process that can be stopped.

A damaged or hostile file can keep a parser busy for minutes, or crash it. Here
that costs one child process, not the server. This module stays light: the
parsers are imported in the child only.
"""
import logging
import multiprocessing
import os
import signal
import tempfile
import threading

from src import arxiv_client, config

logger = logging.getLogger("summariq")

LATEX_TIMEOUT = 30  # seconds; real papers take under one

# "spawn", because forking a server that runs threads is not safe.
_context = multiprocessing.get_context("spawn")
# One paper at a time, which keeps memory use low.
_slot = threading.Lock()


class ParseError(ValueError):
    """The paper cannot be read; the message is safe to show to the user."""


class TooSlow(ParseError):
    """Reading was stopped after the time limit."""


class ParserBusy(Exception):
    """Other papers are being read; the message is safe to show to the user."""


def read_file(data, suffix, name):
    """Read an uploaded .tex or .pdf file."""
    return _read(data, suffix, name, {})


def read_project(files, name, known):
    """Read LaTeX source given as {path: text}. `known` replaces parsed fields."""
    return _read(files, ".tex", name, known)


def read_pdf(data, name, known):
    return _read(data, ".pdf", name, known)


def read_arxiv(meta):
    """Read an arXiv paper, from its LaTeX source when that is usable."""
    known = {
        "title": meta.title,
        "authors": meta.authors,
        "abstract_latex": meta.abstract,
        "source_url": meta.url,
    }
    if files := arxiv_client.fetch_source(meta.id):
        try:
            return read_project(files, meta.id, known)
        except ParseError as e:
            logger.info("Using the PDF of %s: %s", meta.id, e)
    return read_pdf(arxiv_client.fetch_pdf(meta.id), meta.id, known)


def _read(source, suffix, name, known):
    limit = config.PARSE_TIMEOUT
    if suffix == ".tex":
        limit = min(limit, LATEX_TIMEOUT)
    if not _slot.acquire(timeout=config.PARSE_TIMEOUT):
        raise ParserBusy("Many papers are being read right now. Please try again.")
    try:
        # Made here, so it is removed even when the child is stopped.
        with tempfile.TemporaryDirectory() as folder:
            if isinstance(source, bytes):
                path = os.path.join(folder, "paper" + suffix)
                with open(path, "wb") as f:
                    f.write(source)
                source = path
            return run(_parse, source, suffix, name, known, folder, timeout=limit)
    finally:
        _slot.release()


def _parse(source, suffix, name, known, folder):
    """Runs in the child."""
    from src.extractor.latex_extractor import LatexError, LatexExtractor, merge_project
    from src.extractor.pdf_extractor import PdfError, PdfExtractor
    from src.passages import number_appendix, number_passages, number_updates
    from src.pdf_equations import render

    tempfile.tempdir = folder  # for the images that OCR writes
    try:
        if isinstance(source, dict):
            paper = LatexExtractor().extract(merge_project(source), name)
        else:
            extractor = PdfExtractor() if suffix == ".pdf" else LatexExtractor()
            paper = extractor.extract_sections_from_file(source, name)
    except (LatexError, PdfError) as e:
        raise ParseError(str(e)) from e
    paper |= {"source_type": suffix[1:], **known}
    paper["passages"] = number_passages(paper)
    if not paper["passages"]:
        raise ParseError("No readable text was found in this file.")
    paper["appendix_passages"] = number_appendix(paper)
    paper["update_passages"] = number_updates(paper)
    if suffix == ".pdf":  # here, where it is safe to open the file
        paper["page_images"] = render(source)
    return paper


def run(function, *args, timeout):
    """Call function(*args) in a child process, stopped after `timeout` seconds."""
    receiver, sender = _context.Pipe(duplex=False)
    child = _context.Process(target=_child, args=(sender, function, args), daemon=True)
    with receiver:
        with sender:
            child.start()
        try:
            if not receiver.poll(timeout):
                logger.warning("Stopped reading a paper after %s seconds", timeout)
                raise TooSlow("This paper takes too long to read.")
            result = receiver.recv()
        except EOFError:
            logger.error("The parser crashed")  # its traceback is on stderr
            raise ParseError("This paper could not be read.") from None
        finally:
            _stop(child)
    if isinstance(result, ParseError):
        raise result
    return result


def _child(sender, function, args):
    os.setsid()  # own process group, so that OCR programs stop with it
    try:
        result = function(*args)
    except ParseError as e:
        result = e
    sender.send(result)


def _stop(child):
    # Before join(): until then the process ID cannot belong to anything else.
    try:
        os.killpg(child.pid, signal.SIGKILL)
    except OSError:  # already finished, or not yet in its own group
        child.kill()
    child.join()
    child.close()
