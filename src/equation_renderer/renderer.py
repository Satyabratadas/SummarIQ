import tempfile
import subprocess
import base64
import os

# The LaTeX comes from strangers: no shell commands, and no reading or writing
# files outside the temporary directory.
TEX_ENV = {**os.environ, "openin_any": "p", "openout_any": "p"}
TIMEOUT = 20


def _run(command, cwd):
    """Return False when the tool is missing or takes too long."""
    try:
        subprocess.run(
            command, cwd=cwd, env=TEX_ENV, timeout=TIMEOUT,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False
    return True


def latex_to_png_base64(latex_code: str) -> str | None:
    """
    Convert ANY latex equation → PNG → base64
    Supports: xymatrix, amsmath, diagrams, etc.
    """

    contains_xymatrix = "\\xymatrix" in latex_code

    # wrap into display math unless it is a diagram
    if not contains_xymatrix:
        latex_code = "\\[\n" + latex_code + "\n\\]"

    with tempfile.TemporaryDirectory() as tmpdir:

        tex_file = os.path.join(tmpdir, "eq.tex")
        pdf_file = os.path.join(tmpdir, "eq.pdf")
        png_file = os.path.join(tmpdir, "eq.png")

        TEX_TEMPLATE = r"""
        \documentclass[varwidth=40cm]{standalone}
        \usepackage{amsmath, amssymb, amsfonts}
        \usepackage[all]{xy}
        \begin{document}
        %s
        \end{document}
        """ % latex_code

        # write .tex file
        with open(tex_file, "w") as f:
            f.write(TEX_TEMPLATE)

        # compile latex into pdf
        ran = _run(
            ["pdflatex", "-no-shell-escape", "-interaction=nonstopmode", "eq.tex"],
            tmpdir,
        )

        if not ran or not os.path.exists(pdf_file):
            return None

        # pdf → png
        ran = _run(
            ["convert", "-density", "300", pdf_file, "-quality", "100", png_file],
            tmpdir,
        )

        if not ran or not os.path.exists(png_file):
            return None

        # read image bytes → base64
        with open(png_file, "rb") as f:
            return base64.b64encode(f.read()).decode("utf-8")

