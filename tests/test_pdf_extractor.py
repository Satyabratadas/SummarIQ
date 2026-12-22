import pypdfium2 as pdfium
import pytest

from src.extractor.pdf_extractor import Line, PdfError, PdfExtractor

SAMPLES = "src/data/Test_pdf"


def names(paper):
    return [s["name"] for s in paper["sections"]]


def test_reads_title_abstract_and_sections():
    paper = PdfExtractor().extract_sections_from_file(f"{SAMPLES}/tower.pdf", "tower.pdf")
    assert paper["title"].startswith("On a sequence of singular ball quotient")
    assert paper["abstract"].startswith("Starting from computer experiments")
    assert names(paper)[0] == "Introduction"
    assert names(paper)[-1] == "Conclusion"
    assert paper["ocr_pages"] == []


def test_finds_small_caps_headings():
    paper = PdfExtractor().extract_sections_from_file(f"{SAMPLES}/sm.pdf", "sm.pdf")
    assert names(paper) == [
        "Introduction", "Surjectivity results", "Experiments and examples",
    ]


@pytest.fixture
def scan(tmp_path):
    """The first two pages of a real paper, as images with no text layer."""
    doc = pdfium.PdfDocument(f"{SAMPLES}/tower.pdf")
    pages = [doc[i].render(scale=200 / 72).to_pil().convert("RGB") for i in range(2)]
    doc.close()
    path = tmp_path / "scan.pdf"
    pages[0].save(path, save_all=True, append_images=pages[1:], resolution=200)
    return str(path)


def test_scanned_pdf_uses_ocr(scan):
    paper = PdfExtractor().extract_sections_from_file(scan, "scan.pdf")
    assert paper["ocr_pages"] == [1, 2]
    assert "ball quotient" in paper["title"]
    assert "computer experiments" in paper["abstract"]
    assert "Introduction" in names(paper)


def test_limits(scan):
    with pytest.raises(PdfError, match="limit is 1"):
        PdfExtractor(max_pages=1).extract_sections_from_file(scan, "scan.pdf")
    with pytest.raises(PdfError, match="scanned pages"):
        PdfExtractor(max_ocr_pages=1).extract_sections_from_file(scan, "scan.pdf")


def test_damaged_pdf(tmp_path):
    path = tmp_path / "bad.pdf"
    path.write_bytes(b"not a pdf")
    with pytest.raises(PdfError):
        PdfExtractor().extract_sections_from_file(str(path), "bad.pdf")


def split(*texts):
    lines = [Line(t, 14 if t[0] == "#" else 10, page=1) for t in texts]
    for line in lines:
        line.text = line.text.lstrip("#")
    return PdfExtractor()._split_sections(lines, 10, "")


def test_table_of_contents_is_not_content():
    body = "The body text of this section is long enough to count."
    _, sections = split(
        "#1 Introduction", "3", "#2 Our Approach", "5", "#References", "9",
        "#1 Introduction", body, "#2 Our Approach", body, body, body, body,
        "#References", "[1] Someone",
    )
    assert [s["name"] for s in sections] == ["Introduction", "Our Approach"]
    assert "Someone" not in sections[-1]["content"]
    assert sections[0]["content"] == body


def test_joins_words_split_across_lines():
    assert PdfExtractor._join(["a hyphen-", "ated word"]) == "a hyphenated word"
