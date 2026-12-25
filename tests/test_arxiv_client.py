import gzip
import io
import os
import tarfile
import tracemalloc

import pytest
import requests

from src import arxiv_client, config
from src.arxiv_client import ArxivError, parse_id

DOC = r"\documentclass{article}\begin{document}Hi\end{document}"


@pytest.mark.parametrize("text, expected", [
    ("1706.03762", "1706.03762"),
    (" arXiv:1706.03762v5 ", "1706.03762v5"),
    ("https://arxiv.org/abs/2510.08387v1", "2510.08387v1"),
    ("http://www.arxiv.org/pdf/2510.08387v1.pdf?download=1", "2510.08387v1"),
    ("https://arxiv.org/abs/math.AG/0601001", "math.AG/0601001"),
    ("https://doi.org/10.48550/arXiv.2106.09685", "2106.09685"),
    ("arXiv:2106.09685v2 [cs.CL]", "2106.09685v2"),
])
def test_parse_id(text, expected):
    assert parse_id(text) == expected


@pytest.mark.parametrize("text", [
    "", "hello", "https://example.com/1706.03762/x", "../1706",
    "https://ieeexplore.ieee.org/document/4385722", "10.1109/TPAMI.2016.2577031",
])
def test_parse_id_rejects(text):
    with pytest.raises(ArxivError):
        parse_id(text)


def unpack(data):
    return arxiv_client.unpack(io.BufferedReader(io.BytesIO(data)))


def tar(files):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as t:
        for name, text in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(text)
            t.addfile(info, io.BytesIO(text.encode()))
    return buffer.getvalue()


def test_unpack():
    assert unpack(tar({"main.tex": DOC, "fig.png": "x"})) == {"main.tex": DOC}
    assert unpack(gzip.compress(DOC.encode())) == {"main.tex": DOC}
    assert unpack(b"%PDF-1.5") is None
    assert unpack(tar({"readme.txt": "x"})) is None


def test_unpack_limits_size(monkeypatch):
    for name in ("MAX_UNPACKED", "MAX_TEXT"):
        with monkeypatch.context() as m:
            m.setattr(arxiv_client, name, 10)
            assert unpack(gzip.compress(DOC.encode())) is None
            assert unpack(tar({"main.tex": DOC})) is None


def test_damaged_source():
    whole = tar({"main.tex": DOC + os.urandom(5000).hex()})
    for data in (whole[:-2000], whole[:3000] + b"x" * 500 + whole[3500:]):
        with pytest.raises(ArxivError, match="damaged"):
            unpack(data)


class Server:
    """Stands in for arXiv."""

    status_code = 200

    def __init__(self, chunks):
        self.chunks = chunks

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def raise_for_status(self):
        pass

    def iter_content(self, _):
        yield from self.chunks


@pytest.fixture
def serve(monkeypatch):
    monkeypatch.setattr(arxiv_client, "MIN_INTERVAL", 0)
    return lambda chunks: monkeypatch.setattr(requests, "get", lambda *a, **k: Server(chunks))


def test_figures_are_not_kept_in_memory(serve):
    """AdaBelief: 40 MB of source, of which 0.2 MB is LaTeX."""
    figure = os.urandom(1024 * 1024)

    def archive():
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w|gz") as t:
            files = [(f"{i}.png", figure) for i in range(30)] + [("main.tex", DOC.encode())]
            for name, data in files:
                info = tarfile.TarInfo(name)
                info.size = len(data)
                t.addfile(info, io.BytesIO(data))
                yield buffer.getvalue()
                buffer.seek(0)
                buffer.truncate()
        yield buffer.getvalue()

    serve(archive())
    tracemalloc.start()
    try:
        assert arxiv_client.fetch_source("2010.07468") == {"main.tex": DOC}
        assert tracemalloc.get_traced_memory()[1] < 10 * 1024 * 1024
    finally:
        tracemalloc.stop()


def test_limits_of_a_download(serve, monkeypatch):
    serve([tar({"main.tex": DOC, "a.png": os.urandom(5000).hex()})])
    with monkeypatch.context() as m:
        m.setattr(arxiv_client, "MAX_SOURCE", 100)
        assert arxiv_client.fetch_source("1") is None  # then the PDF is read
        m.setattr(config, "MAX_UPLOAD_MB", 1)
        serve([b"%PDF" + bytes(1024 * 1024)])
        with pytest.raises(ArxivError, match="larger than 1 MB"):
            arxiv_client.fetch_pdf("1")
    monkeypatch.setattr(arxiv_client, "MAX_SECONDS", -1)
    serve([tar({"main.tex": DOC})])
    with pytest.raises(ArxivError, match="not responding"):
        arxiv_client.fetch_source("1")


FEED = """<feed xmlns="http://www.w3.org/2005/Atom"><entry>
<id>http://arxiv.org/abs/1706.03762v7</id><title>Attention Is
  All You Need</title><summary>We propose.</summary>
<author><name>A One</name></author><author><name>B Two</name></author>
</entry></feed>"""


def test_metadata(monkeypatch):
    monkeypatch.setattr(arxiv_client, "_get", lambda url, **p: FEED.encode())
    paper = arxiv_client.fetch_metadata("1706.03762")
    assert paper.id == "1706.03762v7"
    assert paper.title == "Attention Is All You Need"
    assert paper.authors == ["A One", "B Two"]


@pytest.mark.parametrize("answer, message", [
    (b'<feed xmlns="http://www.w3.org/2005/Atom"/>', "no paper 1706.99999"),
    (None, "no paper 1706.99999"),  # a 404
    (b"", "unexpected answer"),
])
def test_unknown_paper(monkeypatch, answer, message):
    monkeypatch.setattr(arxiv_client, "_get", lambda url, **p: answer)
    with pytest.raises(ArxivError, match=message):
        arxiv_client.fetch_metadata("1706.99999")


def test_unpack_ignores_sparse_files():
    """A few bytes can claim to be a file of many gigabytes."""
    info = tarfile.TarInfo("main.tex")
    info.size = 512
    header = bytearray(info.tobuf(tarfile.GNU_FORMAT))
    header[156:157] = tarfile.GNUTYPE_SPARSE
    header[386:398] = b"%011o\0" % 0
    header[398:410] = b"%011o\0" % 512
    header[483:495] = b"%011o\0" % (4 * 1024**3)
    header[148:156] = b" " * 8
    header[148:156] = b"%06o\0 " % sum(header)
    archive = bytes(header) + DOC.encode().ljust(512) + bytes(1024)
    with tarfile.open(fileobj=io.BytesIO(archive)) as t:
        assert t.getmembers()[0].size == 4 * 1024**3
    assert unpack(gzip.compress(archive)) is None
