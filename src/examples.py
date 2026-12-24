"""Results of the example pairs, shipped with the app.

They open at once, also on a host that lost its saved results or while arXiv is down.
To make them again after a new COMPARE_VERSION: python -m src.examples
"""
import json
import re
from functools import lru_cache
from pathlib import Path

from src.arxiv_client import without_version

PATH = Path(__file__).with_suffix(".json")


@lru_cache(maxsize=1)
def _saved():
    return json.loads(PATH.read_text(encoding="utf-8")) if PATH.exists() else {}


def find(first, second, version):
    """The result for two arXiv IDs, or None. Another version of a paper is not the same."""
    saved = _saved()
    if saved.get("version") != version:
        return None
    ids = (first, second)
    result = saved["results"].get("|".join(map(without_version, ids)))
    if result and all(
        i in (without_version(i), paper["url"].rsplit("/abs/", 1)[-1])
        for i, paper in zip(ids, result["papers"], strict=True)
    ):
        return result
    return None


def main():
    from deployment.gradio_app import CHECKED, EXAMPLES
    from src import app, arxiv_client

    results = {}
    for pair in EXAMPLES:
        first, second = (CHECKED[name] for name in pair)
        results[f"{first}|{second}"] = app._compare([
            arxiv_client.fetch_metadata(i) for i in (first, second)
        ])
        print(*pair)
    text = json.dumps({"version": app.COMPARE_VERSION, "results": results}, indent=1)
    PATH.write_text(re.sub(r"\n\s+", "\n", text) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
