"""Extract title, abstract and sections from a PDF.

Pages with a text layer are read directly. Pages without one (scans) go through
Tesseract OCR. Of the equations, only the update lines of algorithms are returned.
"""
import logging
import re
import statistics
from collections import Counter
from dataclasses import dataclass
from itertools import groupby

import pypdfium2 as pdfium
import pytesseract
from pdfminer.high_level import extract_pages
from pdfminer.layout import LAParams, LTChar, LTFigure, LTTextBox, LTTextLineHorizontal
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfminer.pdfparser import PDFSyntaxError
from pdfminer.psexceptions import PSException

from src.extractor.pdf_math import update_lines

logging.getLogger("pdfminer").setLevel(logging.ERROR)  # noisy on valid files

MIN_CHARS_PER_PAGE = 100  # fewer than this means the page is probably a scan
MAX_TITLE_LINES = 4
OCR_DPI = 300
# Math symbols often sit above or below the box of their line. With the default
# overlap (0.5) they split the line and scramble the reading order.
LAYOUT = LAParams(line_overlap=0.1, all_texts=True)
VISIBLE_SCALE = 2  # pixels per point when checking that text can be seen
VISIBLE_CONTRAST = 20  # out of 255

KNOWN_HEADINGS = {
    "abstract", "introduction", "background", "related work", "preliminaries",
    "method", "methods", "methodology", "materials and methods", "experiments",
    "results", "results and discussion", "evaluation", "discussion",
    "limitations", "conclusion", "conclusions", "acknowledgements",
    "acknowledgments", "acknowledgement", "acknowledgment", "references",
    "bibliography", "appendix",
}
END_HEADINGS = {"references", "bibliography"}
SKIP_HEADINGS = {
    "acknowledgements", "acknowledgments", "acknowledgement", "acknowledgment",
}
TABLE_HEADERS = {"method", "methods", "results", "evaluation", "background"}
# Top-level only ("2 Method", "IV. Results"); subsections stay in their parent.
NUMBERED = re.compile(r"^(?:\d{1,2}|[IVX]{1,5})\.?\s+(?=[A-Z])")

# A math font in many journals, by the typesetter Advent, does not say which
# characters it draws: "1" is printed as ∞ and "¼" as =, and a minus sign comes out
# as no character at all. Each of these was checked against a printed page.
ADVENT_MATH = "AdvP4C4E74"
ADVENT_SYMBOLS = {
    "1": "∞", "2": "∈", "0": "′", "6": "≠", "7": "↦", "!": "→", ">": "⊤", "’": "≃",
    "¼": "=", "þ": "+", "ð": "(", "Þ": ")", "½": "[", "[": "∪", "f": "{", "g": "}",
    "j": "|", "k": "‖", "p": "√",
    "(cid:2)": "·", "(cid:3)": "−", "(cid:4)": "±", "(cid:5)": "°", "(cid:6)": "×",
    "(cid:7)": "≤", "(cid:8)": "⊂", "(cid:9)": "≥", "(cid:10)": "]",
}


def symbol(font, text):
    """The character that is printed, where the font gets it wrong."""
    return ADVENT_SYMBOLS.get(text, text) if font.endswith(ADVENT_MATH) else text


def _fix_symbols(item):
    if isinstance(item, LTChar):
        item._text = symbol(item.fontname, item.get_text())  # there is no public way
    elif hasattr(item, "__iter__"):
        for child in item:
            _fix_symbols(child)


class PdfError(ValueError):
    """The PDF cannot be read; the message is safe to show to the user."""


@dataclass
class Line:
    text: str
    size: float = 0.0  # 0 when unknown (OCR)
    bold: bool = False
    page: int = 0
    font: str = ""
    gap: bool = False  # OCR: an empty line follows


def _heading_name(text):
    return NUMBERED.sub("", text).strip(" .:").lower()


class PdfExtractor:
    """Not for use from several threads at once: PDFium is not thread-safe."""

    def __init__(self, max_pages=100, max_ocr_pages=20):
        self.max_pages = max_pages
        self.max_ocr_pages = max_ocr_pages

    def extract_sections_from_file(self, file_path, file_name):
        self.updates = []
        lines, page_count, ocr_pages = self._read_lines(file_path)
        if not lines:
            raise PdfError("No readable text was found in this PDF.")

        body_size = self._most_used(lines, "size") or 0.0
        body_font = self._most_used(lines, "font")
        title = self._title(lines, body_size)
        abstract, sections = self._split_sections(lines, body_size, body_font)

        return {
            "file_name": file_name,
            "title": title,
            "authors": [],  # not reliably recoverable from page layout
            "abstract": abstract,
            "sections": sections,
            "equations": [],
            "updates": self.updates,
            "full_text": self._join(line.text for line in lines),
            "page_count": page_count,
            "ocr_pages": ocr_pages,
        }

    # Reading pages

    def _read_lines(self, path):
        try:
            doc = pdfium.PdfDocument(path)
        except pdfium.PdfiumError as e:
            raise PdfError("This PDF is damaged or password protected.") from e

        try:
            page_count = len(doc)
            if page_count > self.max_pages:
                raise PdfError(
                    f"This PDF has {page_count} pages; the limit is {self.max_pages}."
                )

            lines, ocr_pages = [], []
            try:
                for number, layout in enumerate(
                    extract_pages(path, laparams=LAYOUT), start=1
                ):
                    _fix_symbols(layout)
                    visible = self._visibility(doc[number - 1])
                    page_lines = self._text_layer(layout, number, visible)
                    if lines_found := update_lines(layout, visible):
                        self.updates.append({"page": number, "lines": lines_found})
                    if sum(len(x.text) for x in page_lines) < MIN_CHARS_PER_PAGE:
                        if self._is_scan(doc[number - 1]):
                            if len(ocr_pages) >= self.max_ocr_pages:
                                raise PdfError(
                                    "This PDF has more than "
                                    f"{self.max_ocr_pages} scanned pages."
                                )
                            page_lines = self._ocr(doc[number - 1], number)
                            ocr_pages.append(number)
                    lines += page_lines
            except (PDFSyntaxError, PDFPasswordIncorrect, PSException) as e:
                raise PdfError("This PDF is damaged or password protected.") from e
        finally:
            doc.close()

        return self._drop_repeated(lines, page_count), page_count, ocr_pages

    @staticmethod
    def _is_scan(page):
        """True when one image covers most of the page."""
        width, height = page.get_size()
        for obj in page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE]):
            left, bottom, right, top = obj.get_bounds()
            if (right - left) * (top - bottom) > 0.5 * width * height:
                return True
        return False

    @staticmethod
    def _visibility(page):
        """Return a check that something is drawn where a character should be.

        Hidden text (white, transparent, covered) could carry instructions for
        the model that no reader of the paper would notice.
        """
        # pdfminer measures from the media box, PDFium from the crop box.
        page.set_cropbox(*page.get_mediabox())
        image = page.render(scale=VISIBLE_SCALE, grayscale=True).to_pil().convert("L")

        def visible(char):
            box = (
                max(int(char.x0 * VISIBLE_SCALE), 0),
                max(int(image.height - char.y1 * VISIBLE_SCALE), 0),
                min(int(char.x1 * VISIBLE_SCALE) + 1, image.width),
                min(int(image.height - char.y0 * VISIBLE_SCALE) + 1, image.height),
            )
            if box[0] >= box[2] or box[1] >= box[3]:
                return False  # outside the page
            darkest, lightest = image.crop(box).getextrema()
            return lightest - darkest >= VISIBLE_CONTRAST

        return visible

    @staticmethod
    def _boxes(layout):
        """The page's text boxes, without the labels inside figures.

        Some PDFs wrap every page in one large "figure"; that text does count.
        """
        for item in layout:
            if isinstance(item, LTFigure):
                if item.width * item.height > 0.8 * layout.width * layout.height:
                    yield from PdfExtractor._boxes(item)
            else:
                yield item

    @staticmethod
    def _text_layer(layout, number, visible):
        lines = []
        for box in PdfExtractor._boxes(layout):
            if not isinstance(box, LTTextBox):
                continue
            for line in box:
                # Horizontal only: skips the arXiv stamp in the margin.
                if not isinstance(line, LTTextLineHorizontal):
                    continue
                # Letters and digits only: math symbols such as the slash of "≠"
                # are often drawn outside their box, and dropping one changes
                # the meaning.
                words = [c for c in line if isinstance(c, LTChar) and c.get_text().isalnum()]
                hidden = {id(c) for c in words if not visible(c)}
                if hidden and len(hidden) == len(words):
                    continue
                kept = [c for c in line if id(c) not in hidden]
                text = "".join(
                    # Epsilon in TeX's math font has no Unicode name in many PDFs.
                    "ϵ" if c.get_text() == "(cid:15)" and "CMMI" in c.fontname
                    else c.get_text() for c in kept
                )
                text = re.sub(r"\(cid:\d+\)", " ", text)
                text = re.sub(r"\s+", " ", text).strip()
                chars = [c for c in kept if isinstance(c, LTChar) and c.upright]
                if not text or not chars:
                    continue
                bold = sum(
                    bool(re.search(r"bold|cmbx|cmcsc|smallcaps|medi|black|heavy", c.fontname, re.I))
                    for c in chars
                )
                lines.append(Line(
                    text,
                    round(statistics.median(c.size for c in chars), 1),
                    bold > len(chars) / 2,
                    number,
                    Counter(c.fontname for c in chars).most_common(1)[0][0],
                ))
        return lines

    @staticmethod
    def _ocr(page, number):
        image = page.render(scale=OCR_DPI / 72).to_pil()
        try:
            text = pytesseract.image_to_string(image, timeout=60)
        except pytesseract.TesseractNotFoundError as e:
            raise PdfError(
                "This PDF is a scan, and OCR is not installed on the server."
            ) from e
        except RuntimeError as e:  # raised by pytesseract on timeout
            raise PdfError(f"OCR took too long on page {number}.") from e
        rows = [t.strip() for t in text.splitlines()]
        return [
            Line(row, page=number, gap=not after)
            for row, after in zip(rows, [*rows[1:], ""], strict=True) if row
        ]

    @staticmethod
    def _drop_repeated(lines, page_count):
        """Remove page numbers and running headers/footers."""
        def key(text):
            return re.sub(r"\d+", "#", text)

        pages = Counter()
        for k, _ in {(key(x.text), x.page) for x in lines}:
            pages[k] += 1
        limit = max(3, page_count * 0.3)
        return [
            x for x in lines
            if not re.fullmatch(r"\d{1,4}", x.text)
            and not (len(x.text) > 5 and pages[key(x.text)] >= limit)
        ]

    # Structure

    @staticmethod
    def _most_used(lines, attr):
        counts = Counter()
        for line in lines:
            if getattr(line, attr):
                counts[getattr(line, attr)] += len(line.text)
        return counts.most_common(1)[0][0] if counts else None

    def _title(self, lines, body_size):
        first = [x for x in lines if x.page == lines[0].page]
        largest = max(x.size for x in first)
        if largest > body_size * 1.1:
            return self._join(x.text for x in first if x.size >= largest - 0.2)
        # OCR: the text above the first gap, unless there is none near the top.
        # Not the codes of a publisher, such as "0-7695-2597-0/06", which have no word.
        first = [x for x in first if re.search(r"[A-Za-z]{3}", x.text)] or first
        for end, line in enumerate(first[:MAX_TITLE_LINES], 1):
            if line.gap:
                return self._join(x.text for x in first[:end])
        return first[0].text  # also for a title set in body size

    @staticmethod
    def _is_heading(line, body_size, body_font):
        text = line.text
        if len(text) > 90 or not re.search(r"[A-Za-z]{3}", text):
            return False
        if _heading_name(text) in KNOWN_HEADINGS:
            return True
        if not NUMBERED.match(text) or text.endswith((",", ";")):
            return False
        if line.size and (line.bold or line.size > body_size * 1.1):
            return True
        if len(text.split()) > 10 or text.endswith("."):
            return False
        # Small caps or capitals; for OCR, where fonts are unknown, any short line.
        return not line.size or line.font != body_font or text.isupper()

    def _split_sections(self, lines, body_size, body_font):
        sections, preamble = [], []
        abstract = None
        current = preamble

        headings = [
            i for i, x in enumerate(lines)
            if self._is_heading(x, body_size, body_font)
        ]
        names = {i: _heading_name(lines[i].text) for i in headings}
        # The last match, because a table of contents also lists "References".
        ends = [i for i in headings if names[i] in END_HEADINGS]
        end = ends[-1] if ends and ends[-1] > len(lines) * 0.3 else len(lines)
        # In a numbered paper, a bare "Method" or "Results" is a table header.
        numbered = sum(bool(NUMBERED.match(lines[i].text)) for i in headings) >= 3

        for i, line in enumerate(lines[:end]):
            # "Abstract. We show ..." and "Abstract—We show ..." on one line
            inline = re.match(r"^abstract\s*[.:—–-]+\s*(\S.*)$", line.text, re.I)
            if inline and abstract is None:
                abstract = current = [Line(inline.group(1), page=line.page)]
                continue
            name = names.get(i)
            if name is None or name in END_HEADINGS or (
                numbered
                and name in TABLE_HEADERS
                and not NUMBERED.match(line.text)
            ):
                current.append(line)
                continue
            if name == "abstract" and abstract is None:
                abstract = current = []
                continue
            current = []
            if name not in SKIP_HEADINGS:
                sections.append((NUMBERED.sub("", line.text).strip(), current))

        result = []
        for name, content in sections:
            text = self._text(content)
            if not text:
                continue
            # A repeated name means the first one was a table-of-contents entry.
            result = [
                x for x in result
                if x["name"].lower() != name.lower() or len(x["content"]) > len(text)
            ]
            result.append(self._section(name, content))
        if not result:
            if self._text(preamble):
                result = [self._section("Full text", preamble)]
        if abstract is None and sections:
            abstract = self._unlabelled_abstract(preamble)
        return self._text(abstract or []), result

    @staticmethod
    def _unlabelled_abstract(preamble):
        """The first run of full-width lines, which skips title and authors."""
        for i in range(len(preamble) - 2):
            if all(len(x.text) > 45 for x in preamble[i:i + 3]):
                return preamble[i:]
        return []

    @classmethod
    def _text(cls, lines):
        return cls._join(x.text for x in lines)

    @classmethod
    def _section(cls, name, lines):
        pages = [
            (page, cls._text(group)) for page, group in groupby(lines, lambda x: x.page)
        ]
        return {"name": name, "content": cls._text(lines), "pages": pages}

    @staticmethod
    def _join(texts):
        """Join lines into prose, repairing words hyphenated across lines."""
        text = re.sub(r"([a-z])-\n([a-z])", r"\1\2", "\n".join(texts))
        return re.sub(r"\s+", " ", text).strip()
