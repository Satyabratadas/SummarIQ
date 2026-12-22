import gzip
import io
import tarfile

import pytest

from src import arxiv_client
from src.arxiv_client import ArxivError, parse_id, unpack

DOC = r"\documentclass{article}\begin{document}Hi\end{document}"


@pytest.mark.parametrize("text, expected", [
    ("1706.03762", "1706.03762"),
    (" arXiv:1706.03762v5 ", "1706.03762v5"),
    ("https://arxiv.org/abs/2510.08387v1", "2510.08387v1"),
    ("http://www.arxiv.org/pdf/2510.08387v1.pdf?download=1", "2510.08387v1"),
    ("https://arxiv.org/abs/math.AG/0601001", "math.AG/0601001"),
])
def test_parse_id(text, expected):
    assert parse_id(text) == expected


@pytest.mark.parametrize("text", ["", "hello", "https://example.com/1706.03762/x", "../1706"])
def test_parse_id_rejects(text):
    with pytest.raises(ArxivError):
        parse_id(text)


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
    monkeypatch.setattr(arxiv_client, "MAX_UNPACKED", 10)
    assert unpack(gzip.compress(DOC.encode())) is None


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


def test_unknown_paper(monkeypatch):
    monkeypatch.setattr(
        arxiv_client, "_get", lambda url, **p: b'<feed xmlns="http://www.w3.org/2005/Atom"/>'
    )
    with pytest.raises(ArxivError, match="no paper"):
        arxiv_client.fetch_metadata("1706.99999")
