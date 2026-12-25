import pypdfium2 as pdfium
import pytest

from src.extractor.pdf_extractor import Line, PdfError, PdfExtractor, symbol

SAMPLES = "tests/samples"


def names(paper):
    return [s["name"] for s in paper["sections"]]


def test_reads_title_abstract_and_sections():
    paper = PdfExtractor().extract_sections_from_file(f"{SAMPLES}/averages.pdf", "averages.pdf")
    assert paper["title"].startswith("On the memory of a moving average")
    assert paper["abstract"].startswith("Starting from a simple counting argument")
    assert names(paper)[0] == "Introduction"
    assert names(paper)[-1] == "Conclusion"
    assert paper["ocr_pages"] == []


def test_finds_small_caps_headings():
    paper = PdfExtractor().extract_sections_from_file(f"{SAMPLES}/squares.pdf", "squares.pdf")
    assert names(paper) == [
        "Introduction", "Differences of squares", "Examples and a table",
    ]


@pytest.fixture
def scan(tmp_path):
    """The first two pages of a paper, as images with no text layer."""
    doc = pdfium.PdfDocument(f"{SAMPLES}/averages.pdf")
    pages = [doc[i].render(scale=200 / 72).to_pil().convert("RGB") for i in range(2)]
    doc.close()
    path = tmp_path / "scan.pdf"
    pages[0].save(path, save_all=True, append_images=pages[1:], resolution=200)
    return str(path)


def test_scanned_pdf_uses_ocr(scan):
    paper = PdfExtractor().extract_sections_from_file(scan, "scan.pdf")
    assert paper["ocr_pages"] == [1, 2]
    assert paper["title"].startswith("On the memory of a moving average")
    assert "Author" not in paper["title"]
    assert "counting argument" in paper["abstract"]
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


def make_pdf(path, content, wrap=False):
    """A one-page PDF with the given drawing commands, maybe inside a form."""
    drawn = content
    if wrap:
        content = b"/X Do"
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R"
        b"/Resources<</Font<</F 5 0 R>>/XObject<</X 6 0 R>>>>>>",
        b"<</Length %d>>stream\n%s\nendstream" % (len(content), content),
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
        b"<</Type/XObject/Subtype/Form/BBox[0 0 612 792]/Resources<</Font<</F 5 0 R>>>>"
        b"/Length %d>>stream\n%s\nendstream" % (len(drawn), drawn),
    ]
    data, offsets = b"%PDF-1.4\n", []
    for i, body in enumerate(objects, 1):
        offsets.append(len(data))
        data += b"%d 0 obj\n%s\nendobj\n" % (i, body)
    table = b"".join(b"%010d 00000 n \n" % o for o in offsets)
    data += b"xref\n0 7\n0000000000 65535 f \n%strailer\n<</Size 7/Root 1 0 R>>\n" % table
    path.write_bytes(data + b"startxref\n%d\n%%%%EOF" % data.index(b"xref\n"))
    return str(path)


def test_hidden_text_is_ignored(tmp_path):
    def text(y, words, style=b""):
        return b"q %s BT /F 11 Tf 72 %d Td (%s) Tj ET Q\n" % (style, y, words)

    content = b"".join(
        text(700 - 20 * i, b"Visible sentence about the topic of this paper.")
        for i in range(5)
    )
    content += text(500, b"HIDDEN white", b"1 1 1 rg")
    content += text(480, b"HIDDEN invisible", b"3 Tr")
    content += text(460, b"HIDDEN covered") + b"q 1 1 1 rg 60 450 300 25 re f Q\n"
    content += text(900, b"HIDDEN outside the page")
    content += b"q 0 0 0.5 rg 60 390 300 25 re f Q\n" + text(400, b"Light on dark 97", b"1 1 1 rg")
    paper = PdfExtractor().extract_sections_from_file(
        make_pdf(tmp_path / "hidden.pdf", content), "hidden.pdf"
    )
    assert "Visible sentence" in paper["full_text"]
    assert "Light on dark 97" in paper["full_text"]
    assert "HIDDEN" not in paper["full_text"]


def test_pages_wrapped_in_a_form_are_read(tmp_path):
    content = b"".join(
        b"BT /F 11 Tf 72 %d Td (A sentence of a paper that sits inside a form.) Tj ET\n" % y
        for y in (700, 680, 660, 640)
    )
    paper = PdfExtractor().extract_sections_from_file(
        make_pdf(tmp_path / "form.pdf", content, wrap=True), "form.pdf"
    )
    assert "inside a form" in paper["full_text"]


def test_symbols_of_a_journal_math_font():
    font = "LBBNID+AdvP4C4E74"
    assert [symbol(font, c) for c in ("1", "¼", "(cid:3)", "x")] == ["∞", "=", "−", "x"]
    assert symbol("LBBNIC+AdvP4C4E59", "1") == "1"  # the digits of another font


def test_a_code_above_the_title_of_a_scan_is_not_the_title():
    lines = [
        Line("Q-7695-2597-", page=1, gap=True), Line("Removing Outliers", page=1, gap=True),
        Line("Kristy Sim", page=1),
    ]
    assert PdfExtractor()._title(lines, 0) == "Removing Outliers"
