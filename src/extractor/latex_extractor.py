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
STATEMENTS = {
    "theorem", "lemma", "proposition", "corollary", "definition", "remark",
    "example", "proof", "conjecture",
}


class LatexError(ValueError):
    """The source cannot be used; the message is safe to show to the user."""


def strip_comments(text):
    text = re.sub(r"\\begin\{comment\}.*?\\end\{comment\}", "", text, flags=re.DOTALL)
    return re.sub(r"(?<!\\)((?:\\\\)*)%.*", r"\1", text)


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

    def include(text, seen):
        def replace(match):
            name = (match.group(1) or match.group(2)).strip()
            for candidate in (name, name + ".tex"):
                path = posixpath.normpath(posixpath.join(root, candidate))
                if path in files and path not in seen:
                    return include(files[path], seen | {path})
            return ""

        return re.sub(
            r"\\(?:input|include|subfile)(?:\s*\{([^}]*)\}|\s+([^\s\\{}]+))",
            replace, text,
        )

    document = include(files[main], {main})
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
        macros = read_macros(content)
        content = content[max(content.rfind("\\documentclass"), 0):]
        body = content.split("\\begin{document}", 1)[-1].split("\\end{document}", 1)[0]
        # Shortcuts for whole environments, such as \be ... \ee
        shortcuts = {
            name: macro for name, macro in macros.items()
            if re.search(rf"\\(?:begin|end)\{{(?:{DISPLAY_ENVS})\*?\}}", macro.body)
        }
        body = expand(body, shortcuts, max_chars=2 * len(body))
        body = re.split(r"\\begin\{thebibliography\}|\\bibliography\s*\{", body)[0]

        abstract = self._abstract(content)
        return {
            "file_name": file_name,
            "title": self._plain(self._argument(content, "title")) or None,
            "authors": [
                a for a in map(self._plain, self._arguments(content, "author")) if a
            ],
            "abstract": self.clean_latex(abstract),
            "abstract_latex": abstract,
            "sections": self._sections(body),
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
        """Titles and names: keep math, drop footnotes and formatting."""
        text = re.sub(r"\\(?:thanks|footnote|inst|orcidlink)\s*\{[^{}]*\}", "", text)
        text = re.sub(r"\\\\|~|\\(?:newline|and|And|AND)\b", " ", text)
        parts = re.split(r"(\$[^$]*\$)", text)
        for i in range(0, len(parts), 2):
            parts[i] = re.sub(r"\\[a-zA-Z]+\*?", "", parts[i])
            parts[i] = re.sub(r"[{}]", "", parts[i])
        return re.sub(r"\s+", " ", "".join(parts)).strip()

    def _abstract(self, content):
        match = re.search(
            r"\\begin\{abstract\}(.+?)\\end\{abstract\}", content, re.DOTALL
        )
        return (match.group(1) if match else self._argument(content, "abstract")).strip()

    def _sections(self, body):
        starts = []
        for m in re.finditer(r"\\section\*?\s*(?:\[[^\]]*\]\s*)?(?=\{)", body):
            name, end = read_group(body, m.end())
            if name is not None:
                starts.append((m.start(), end, self._plain(name)))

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


def readable(latex):
    """LaTeX prose as text with $math$, close enough to compare with the paper."""
    math = []

    def keep(m):
        raw = next((g for g in (
            m.group("body"), m.group("bracket"), m.group("dollars")) if g), None)
        if raw is None:
            inline = _substitute(m.group("inline") or m.group("paren") or "").strip()
            math.append(f"${inline}$" if inline else "")
        else:
            shown = to_katex(raw, m.group("env") or "", {})
            math.append(f" $${shown}$$ " if shown else " [formula] ")
        return f"\0{len(math) - 1}\0"

    text = re.sub(
        DISPLAY.pattern
        + r"|(?<!\\)\$(?P<inline>[^$]+?)(?<!\\)\$|\\\((?P<paren>.+?)\\\)",
        keep, latex, flags=re.DOTALL,
    )
    text = re.sub(r"\\(?:label|vspace|hspace|input|includegraphics|bibitem)\*?"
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
    (r"\\(?:nonumber|notag|qedhere|centering|ensuremath|displaylimits|xspace"
     r"|allowbreak|noindent|small|footnotesize)(?![a-zA-Z])", ""),
    (r"\\[mh]space\*?\s*\{[^}]*\}", " "),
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
    raw = re.sub(r"\n\s*\n", "\n", raw).strip().rstrip(",.;").strip()
    if len(raw) < 3 or re.search(r"\\(?:xymatrix|begin\{(?:tikz|picture)|includegraphics)", raw):
        return ""
    if env in ("align", "alignat", "flalign"):
        return f"\\begin{{aligned}}{raw}\\end{{aligned}}"
    if env in ("gather", "multline"):
        return f"\\begin{{gathered}}{raw}\\end{{gathered}}"
    if env == "eqnarray":
        return f"\\begin{{array}}{{rcl}}{raw}\\end{{array}}"
    return raw
