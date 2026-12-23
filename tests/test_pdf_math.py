from types import SimpleNamespace

import pytest
from pdfminer.layout import LTChar, LTLine
from pdfminer.pdfcolor import PREDEFINED_COLORSPACE
from pdfminer.pdfinterp import PDFGraphicState

from src.extractor.pdf_math import update_lines
from src.passages import number_updates

MAIN, SMALL = 10, 7


def char(text, x, shift=0, font="CMMI10", size=MAIN, width=5):
    fontname = SimpleNamespace(
        fontname="ABCDEF+" + font, is_vertical=lambda: False, get_descent=lambda: -0.96 if "CMEX" in font else -0.2,
    )
    return LTChar(
        (1, 0, 0, 1, x, 500 + shift), fontname, size, 1, 0, text, width / size, 0,
        PREDEFINED_COLORSPACE["DeviceGray"], PDFGraphicState(),
    )


def index(text, x, shift=-1.5):
    return char(text, x, shift, "CMR7", SMALL, 4)


# θ_t ← α · m̂_t/(√v̂ + ϵ), the way TeX places it.
UPDATE = [
    char("θ", 100), index("t", 105), char("←", 112, font="CMSY10"), char("α", 120),
    char("m", 130, width=8), char("b", 131, font="CMEX10", width=6), index("t", 138),
    char("/", 143), char("(", 148, font="CMR10"), char("√", 152, 7.6, "CMSY10", width=8),
    char("v", 160), char("b", 160, font="CMEX10"), LTLine(0.4, (160, 508), (166, 508)),
    char("+", 170, font="CMR10"), char("(cid:15)", 178), char(")", 183, font="CMR10"),
]


def lines(items):
    return [latex for _, latex in update_lines(items)]


def test_hats_roots_and_indices():
    assert lines(UPDATE) == [
        r"\theta_{t} \leftarrow\alpha\hat{m}_{t} / (\sqrt{\hat{v}} + \epsilon)"
    ]


def test_a_comment_after_the_line_is_left_out():
    comment = [char(c, 190 + 5 * i, font="Times") for i, c in enumerate("(Update)")]
    assert lines(UPDATE + comment) == lines(UPDATE)


@pytest.mark.parametrize("extra", [
    char("P", 141, 8, "CMEX10"),  # a sum sign
    char("x", 185, font="Times"),  # goes on in another font
    char("⊕", 125, font="CMSY10"),  # not known
    LTLine(0.4, (120, 503), (126, 503)),  # a fraction
    char("(", 125, font="CMR10"),  # a bracket is missing
])
def test_incomplete_lines_are_refused(extra):
    assert lines(UPDATE + [extra]) == []


def test_lines_go_to_the_passage_with_their_arrow():
    paper = {
        "passages": [
            {"id": 1, "page": 1, "display": "a ← b"}, {"id": 2, "page": 2, "display": "c ← d e ← f"},
            {"id": 3, "page": 2, "display": "g ← h"},
        ],
        "updates": [{"page": 2, "lines": [(0, "c"), (2, "g")]}],
    }
    assert [(p["id"], p["display"]) for p in number_updates(paper)] == [(2, "$c$"), (3, "$g$")]
