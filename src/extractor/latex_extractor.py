"""Extract title, authors, abstract, sections and equations from LaTeX source."""
import posixpath
import re

from src.extractor.latex_macros import expand, read_macros, read_group

DISPLAY_ENVS = "equation|align|gather|multline|eqnarray|displaymath|alignat|flalign"
DISPLAY = re.compile(
    rf"\\begin\{{(?P<env>(?:{DISPLAY_ENVS})\*?)\}}(?P<body>.*?)\\end\{{(?P=env)\}}"
    r"|(?<!\\)\\\[(?P<bracket>.*?)\\\]"
    r"|(?<!\\)\$\$(?P<dollars>.*?)\$\$",
    re.DOTALL,
)
MAX_EQUATION_CHARS = 1500
MAX_DOCUMENT_CHARS = 3_000_000  # the largest of 57 real papers has 440,000
MAX_INCLUDE_DEPTH = 20
STATEMENTS = {
    "theorem", "lemma", "proposition", "corollary", "definition", "remark",
    "example", "proof", "conjecture",
}


class LatexError(ValueError):
    """The source cannot be used; the message is safe to show to the user."""


def strip_comments(text):
    """Remove everything the compiled paper does not show to its readers."""
    text = re.sub(r"(?<!\\)((?:\\\\)*)%.*", r"\1", text)
    text = _drop_blocks(text, r"\\begin\{comment\}", r"\\end\{comment\}")
    text = _drop_blocks(text, r"\\iffalse(?![a-zA-Z])", r"\\(?:else|fi)(?![a-zA-Z])")
    return _drop_white_text(text)


def _drop_blocks(text, start, end):
    start, end = re.compile(start), re.compile(end)
    out, pos = [], 0
    while (opened := start.search(text, pos)) and (closed := end.search(text, opened.end())):
        out.append(text[pos:opened.start()])
        pos = closed.end()
    return "".join(out) + text[pos:]


WHITE = r"(?:\{\s*white\s*\}|\[(?:rgb|RGB|gray|HTML)\]\s*\{\s*(?:1(?:\.0*)?|255|FFFFFF|[,\s])+\})"
WHITE_TEXT = re.compile(
    rf"\\textcolor\s*{WHITE}\s*(?=\{{)|(?=\{{\s*\\color\s*{WHITE})", re.IGNORECASE
)


def _drop_white_text(text):
    out, pos, unbalanced = [], 0, 0
    # Each unbalanced group is read to the end of the file, so stop after a few.
    while unbalanced < 20 and (m := WHITE_TEXT.search(text, pos)):
        content, end = read_group(text, m.end())
        out.append(text[pos:m.start()])
        if content is None:  # keep the text and move on
            unbalanced += 1
            end = max(m.end(), m.start() + 1)
            out.append(text[m.start():end])
        pos = end
    return "".join(out) + text[pos:]


def merge_project(files):
    """Turn {path: text} into one document, following \\input and \\include.

    Style files are not included, except for the macros they define.
    """
    files = {posixpath.normpath(k): strip_comments(v) for k, v in files.items()}
    mains = [
        k for k, v in files.items()
        if "\\documentclass" in v and "\\begin{document}" in v
    ]
    if not mains:
        raise LatexError("No main LaTeX document was found.")
    main = max(mains, key=lambda k: len(files[k]))
    root = posixpath.dirname(main)
    size = 0

    def include(path, seen):
        # Files that include each other many times could grow without end.
        nonlocal size
        size += len(files[path])
        if size > MAX_DOCUMENT_CHARS or len(seen) > MAX_INCLUDE_DEPTH:
            raise LatexError("This LaTeX project is too large.")

        def replace(match):
            name = (match.group(1) or match.group(2)).strip()
            for candidate in (name, name + ".tex"):
                path = posixpath.normpath(posixpath.join(root, candidate))
                if path in files and path not in seen:
                    return include(path, seen | {path})
            return ""

        return re.sub(
            r"\\(?:input|include|subfile)(?:\s*\{([^}]*)\}|\s+([^\s\\{}]+))",
            replace, files[path],
        )

    document = include(main, {main})
    if "\\includepdf" in document and len(document) < 5000:
        raise LatexError("This LaTeX source only wraps a PDF.")
    styles = "\n".join(v for k, v in files.items() if k.endswith((".sty", ".cls")))
    return styles + "\n" + document if styles else document


class LatexExtractor:
    def clean_latex(self, text):
        """Plain text for the T5 backend."""
        text = re.sub(r"\\cite\{.*?\}", "", text)
        text = re.sub(r"\\ref\{.*?\}", "", text)
        text = re.sub(r"\\[a-zA-Z]+\*", "", text)
        text = re.sub(r"\\[a-zA-Z]+\{.*?\}", "", text)
        text = re.sub(r"\\[a-zA-Z]+", "", text)
        text = text.replace("{", "").replace("}", "")
        return text

    def extract_sections_from_file(self, file_path, file_name):
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            return self.extract(strip_comments(f.read()), file_name)

    def extract(self, content, file_name):
        """`content` is one document with comments already removed."""
        if len(content) > MAX_DOCUMENT_CHARS:
            raise LatexError("This LaTeX document is too large.")
        macros = read_macros(content)
        content = content[max(content.rfind("\\documentclass"), 0):]
        body = content.split("\\begin{document}", 1)[-1].split("\\end{document}", 1)[0]
        # Shortcuts for whole environments, such as \be ... \ee
        shortcuts = {
            name: macro for name, macro in macros.items()
            if re.search(rf"\\(?:begin|end)\{{(?:{DISPLAY_ENVS})\*?\}}", macro.body)
        }
        body = expand(body, shortcuts, max_chars=2 * len(body))
        body, appendix = _split_bibliography(body)

        abstract = self._abstract(content)
        return {
            "file_name": file_name,
            "title": self._plain(self._argument(content, "title")) or None,
            "authors": [
                a for a in map(self._plain, self._arguments(content, "author")) if a
            ],
            "abstract": self.clean_latex(abstract),
            "abstract_latex": abstract,
            "sections": self._sections(body, macros),
            "appendix": self._sections(appendix, macros) if "\\section" in appendix else [],
            "equations": self._equations(body, macros),
            "macros": macros,
        }

    @staticmethod
    def _arguments(text, command):
        found = []
        for m in re.finditer(rf"\\{command}\s*(?:\[[^\]]*\]\s*)?(?=\{{)", text):
            value, _ = read_group(text, m.end())
            if value is not None:
                found.append(value)
        return found

    def _argument(self, text, command):
        return next(iter(self._arguments(text, command)), "")

    @staticmethod
    def _plain(text):
        """Titles and names: keep math, drop footnotes, labels and formatting."""
        text = _visible(text)
        text = re.sub(r"\\(?:thanks|footnote|inst|orcidlink)\s*\{[^{}]*\}", "", text)
        text = re.sub(r"\\\\|~|\\(?:newline|and|And|AND)\b", " ", text)
        parts = re.split(r"(\$[^$]*\$)", text)
        for i in range(1, len(parts), 2):
            parts[i] = f"${_substitute(parts[i][1:-1]).strip()}$"
        for i in range(0, len(parts), 2):
            parts[i] = re.sub(r"\\(?:[,;:! ]|q?quad(?![a-zA-Z]))", " ", parts[i])
            parts[i] = re.sub(r"\\[a-zA-Z]+\*?", "", parts[i])
            parts[i] = re.sub(r"[{}]", "", parts[i])
        return re.sub(r"\s+", " ", "".join(parts)).strip()

    def _abstract(self, content):
        match = re.search(
            r"\\begin\{abstract\}(.+?)\\end\{abstract\}", content, re.DOTALL
        )
        return (match.group(1) if match else self._argument(content, "abstract")).strip()

    def _sections(self, body, macros):
        starts = []
        for m in re.finditer(r"\\section\*?\s*(?:\[[^\]]*\]\s*)?(?=\{)", body):
            name, end = read_group(body, m.end())
            if name is not None:
                starts.append((m.start(), end, self._plain(expand(name, macros))))

        sections = []
        for i, (_, start, name) in enumerate(starts):
            end = starts[i + 1][0] if i + 1 < len(starts) else len(body)
            sections.append((name, body[start:end].strip()))
        if not sections:
            text = re.sub(
                r"\\begin\{abstract\}.*?\\end\{abstract\}", "", body, flags=re.DOTALL
            )
            sections = [("Full text", text.strip())]
        return [
            {"name": name, "content": self.clean_latex(text), "latex": text}
            for name, text in sections if text
        ]

    @staticmethod
    def _equations(body, macros):
        """Display equations, most referenced first, ready for KaTeX."""
        found = []
        for order, m in enumerate(DISPLAY.finditer(body)):
            raw = m.group("body") or m.group("bracket") or m.group("dollars") or ""
            labels = re.findall(r"\\label\s*\{([^}]*)\}", raw)
            refs = sum(
                len(re.findall(rf"\\(?:eq|c|C|auto)?ref\s*\{{{re.escape(x)}\}}", body))
                for x in labels
            )
            latex = to_katex(raw, m.group("env") or "", macros)
            if latex and len(latex) <= MAX_EQUATION_CHARS:
                found.append((-refs, not labels, order, latex))
        return list(dict.fromkeys(latex for *_, latex in sorted(found)))


BIBLIOGRAPHY = re.compile(
    r"\\begin\{thebibliography\}.*?(?:\\end\{thebibliography\}|\Z)|\\bibliography\s*\{[^}]*\}",
    re.DOTALL,
)


def _visible(text):
    """A heading as printed: no labels, and no second version for the PDF bookmarks."""
    text = re.sub(r"\\label\s*\{[^{}]*\}", "", text)
    text = re.sub(r"\\\w*ref\*?\s*\{[^{}]*\}", "[ref]", text)
    out, pos = [], 0
    for m in re.finditer(r"\\(texorpdfstring|ensuremath)\s*(?=\{)", text):
        if m.start() < pos:
            continue
        shown, end = read_group(text, m.end())
        if shown is None:
            continue
        in_math = len(re.findall(r"(?<!\\)\$", text[:m.start()])) % 2
        if m[1] == "texorpdfstring":
            gap = re.compile(r"\s*").match(text, end).end()
            _, end = read_group(text, gap)
            shown = _visible(shown)
        elif not in_math:
            shown = "$" + shown.replace("$", "") + "$"
        out += [text[pos:m.start()], shown]
        pos = end
    return "".join(out) + text[pos:]


def _split_bibliography(body):
    """(main part, what follows the references)."""
    first = BIBLIOGRAPHY.search(body)
    if not first:
        return body, ""
    return body[:first.start()], BIBLIOGRAPHY.sub("", body[first.end():])


# "$x \colorbox{green}{$+ y$}$" is one formula: the inner $ do not end it.
BOXED = re.compile(
    r"\\(?:colorbox|fcolorbox\s*\{[^{}]*\}|fbox|framebox|boxed|hl|mbox|text)\s*"
    r"(?:\{[^{}$]*\}\s*)?\{\s*\$([^$]*)\$\s*\}"
)


# What only sets the layout, such as "\hskip 0.9em plus 0.3em" or the "{2}{*}" of
# "\multirow{2}{*}{shown}", and definitions of commands.
# Only names of lengths, such as "\linewidth": any other command after one of these is text.
REGISTER = r"\\(?:[a-zA-Z]*(?:sep|skip|indent|width|height|depth)|fill|p@|z@)(?![a-zA-Z@])"
LENGTH = (
    rf"(?:[-+]?\s*(?:(?:\d+\.?\d*|\.\d+)\s*(?:(?:em|ex|pt|pc|cm|mm|in|bp|sp)(?![a-zA-Z])|{REGISTER})"
    rf"|{REGISTER}))"
)
GROUP = r"\s*(?:\[[^\]]*\]\s*)*\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}"
LAYOUT = re.compile("|".join((
    # Commands such as "\noindent" take no length, so a number after them is text.
    r"\\(?!(?:noindent|smallskip|medskip|bigskip|unskip|removelastskip)(?![a-zA-Z]))"
    r"(?:[hv]skip|kern|[hv]glue|[a-zA-Z]+(?:sep|skip|indent|width|height))(?![a-zA-Z])\s*=?\s*"
    rf"(?:\{{\s*{LENGTH}\s*\}}|{LENGTH}(?:\s*plus\s*{LENGTH})?(?:\s*minus\s*{LENGTH})?)",
    rf"\\specialrule(?:{GROUP}){{3}}",
    r"\\(?:rule|setlength|addtolength|setcounter|resizebox|multicolumn|multirow|fontsize)\*?"
    rf"(?:{GROUP}){{2}}",
    rf"\\(?:(?:re)?newcommand|providecommand|DeclareMathOperator)\*?"
    rf"(?:\s*\\[a-zA-Z]+|{GROUP}){GROUP}",
    rf"\\begin\s*\{{(?:wrapfigure|wraptable|tabularx|tabular\*)\}}(?:{GROUP}){{2}}",
    rf"\\begin\s*\{{(?:tabular|array|minipage|adjustbox|multicols)\}}{GROUP}",
    rf"\\(?:raisebox|parbox|scalebox|captionsetup|cline|cmidrule\s*(?:\([a-z]*\))?){GROUP}",
    r"\\(?:addlinespace|\\)\s*\[[^\]]*\]",
)))


def readable(latex):
    """LaTeX prose as text with $math$, close enough to compare with the paper."""
    math = []

    def keep(m):
        raw = next((g for g in (
            m.group("body"), m.group("bracket"), m.group("dollars")) if g), None)
        if raw is None:
            inline = m.group("nested") or m.group("inline") or m.group("paren") or ""
            inline = BOXED.sub(r"{\1}", inline)
            inline = _substitute(inline).strip()
            math.append(f"${inline}$" if inline else "")
        else:
            shown = to_katex(BOXED.sub(r"{\1}", raw), m.group("env") or "", {})
            math.append(f" $${shown}$$ " if shown else " [formula] ")
        return f"\0{len(math) - 1}\0"

    text = re.sub(
        DISPLAY.pattern
        + r"|(?<!\\)\$(?P<nested>(?:\{\s*\$[^$]*\$\s*\}|(?!\{\s*\$)[^$])+?)(?<!\\)\$"
        + r"|(?<!\\)\$(?P<inline>[^$]+?)(?<!\\)\$|\\\((?P<paren>.+?)\\\)",
        keep, latex, flags=re.DOTALL,
    )
    text = LAYOUT.sub(" ", text)
    text = re.sub(r"\\(?:label|vspace|hspace|input|includegraphics|bibitem|color|textcolor)\*?"
                  r"\s*(?:\[[^\]]*\])?\s*\{[^{}]*\}", "", text)
    text = re.sub(r"\\(?:(?:sub)+section|(?:sub)?paragraph)\*?\s*\{([^{}]*)\}",
                  r" \1. ", text)
    text = re.sub(r"~?\\[cC]ite\w*\*?\s*(?:\[[^\]]*\]\s*)*\{[^{}]*\}", " [citation]", text)
    text = re.sub(r"\\\w*ref\*?\s*\{[^{}]*\}", "[ref]", text)
    text = re.sub(r"\\begin\{(\w+)\*?\}(?:\[[^\]]*\])?",
                  lambda m: f" {m[1].capitalize()}: " if m[1] in STATEMENTS else " ", text)
    text = re.sub(r"\\end\{\w+\*?\}", " ", text)
    text = re.sub(r"\\item(?![a-zA-Z])", " • ", text)
    text = re.sub(r"\\([%&#_$ ])", r"\1", text).replace("\\\\", " ").replace("~", " ")
    text = re.sub(r"\\[a-zA-Z]+\*?|[{}]", "", text)
    text = text.replace("``", "“").replace("''", "”")
    text = re.sub(r"\0(\d+)\0", lambda m: math[int(m[1])], text)
    return re.sub(r"\s+", " ", text).strip()


# Commands KaTeX lacks, with the closest thing it has.
KATEX_SUBSTITUTES = [
    (r"\\label\s*\{[^}]*\}", ""),
    (r"\\qty\s*(?=[(\[|])", ""),  # only sizes the bracket
    (r"\\(?:nonumber|notag|qedhere|centering|ensuremath|displaylimits|xspace"
     r"|allowbreak|noindent|small|footnotesize)(?![a-zA-Z])", ""),
    (r"\\[mhv]space\*?\s*\{[^}]*\}", " "),
    (r"\\(?:eq|c|C|auto)?ref\*?\s*\{[^{}]*\}", r"\\text{[ref]}"),
    (r"\\footnote\s*\{[^{}]*\}", ""),
    (r"\\mathbbm(?![a-zA-Z])", r"\\mathbb"),
    # "\\hat\\mathbf{v}" works in LaTeX, but not in KaTeX.
    (r"(\\(?:hat|widehat|tilde|widetilde|bar|overline|vec|dot)\s*)"
     r"(\\(?:math(?:bf|it|rm|sf|bb|cal|frak|scr)|bm|boldsymbol)\s*(?:\{[^{}]*\}|\\?[a-zA-Z]+))", r"\1{\2}"),
    # Names that style files often generate, such as \calN and \bbZ.
    (r"\\(cal|bb|frak|scr)([A-Z])(?![a-zA-Z])", r"\\math\1{\2}"),
    (r"\\mathhyphen(?![a-zA-Z])", r"\\text{-}"),
    (r"\\(?:mbox|textsc|textnormal|textup)(?![a-zA-Z])", r"\\text"),
    (r"\\(Tilde|Hat|Bar|Vec|Dot)(?![a-zA-Z])", lambda m: "\\" + m[1].lower()),
]


def _substitute(latex):
    for pattern, replacement in KATEX_SUBSTITUTES:
        latex = re.sub(pattern, replacement, latex)
    return latex


def to_katex(raw, env, macros):
    env = env.rstrip("*")
    if env == "alignat":
        raw = re.sub(r"^\s*\{\d+\}", "", raw)
    raw = _substitute(expand(raw, macros))
    raw = re.sub(r"\n\s*\n", "\n", raw).strip()
    if not re.search(r"\\(?:right|[bB]igg?[rlm]?)\s*\.$", raw):  # "\right." is one unit
        raw = raw.rstrip(",.;").strip()
    raw = re.sub(r"(?<!\\)((?:\\\\)*)\\$", r"\1", raw).strip()  # half of a final "\ "
    if len(raw) < 3 or re.search(r"\\(?:xymatrix|begin\{(?:tikz|picture)|includegraphics)", raw):
        return ""
    if env in ("align", "alignat", "flalign"):
        return f"\\begin{{aligned}}{raw}\\end{{aligned}}"
    if env in ("gather", "multline"):
        return f"\\begin{{gathered}}{raw}\\end{{gathered}}"
    if env == "eqnarray":
        return f"\\begin{{array}}{{rcl}}{raw}\\end{{array}}"
    return raw
