import os
import subprocess
import time

import pytest

from src import config, parsing
from src.parsing import ParseError, ParserBusy, TooSlow, read_file, read_project, run


# These run in the child process, so they must be importable.
def start_program_and_hang(pid_file):
    program = subprocess.Popen(["sleep", "60"])
    with open(pid_file + ".tmp", "w") as f:
        f.write(str(program.pid))
    os.rename(pid_file + ".tmp", pid_file)
    time.sleep(60)


def crash():
    os._exit(1)


def is_running(pid):
    state = subprocess.run(
        ["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True
    ).stdout.strip()
    return bool(state) and not state.startswith("Z")


def test_timeout_also_stops_started_programs(tmp_path):
    pid_file = tmp_path / "pid"
    start = time.monotonic()
    with pytest.raises(TooSlow, match="too long"):
        run(start_program_and_hang, str(pid_file), timeout=8)
    assert time.monotonic() - start < 15
    pid = int(pid_file.read_text())
    for _ in range(20):
        if not is_running(pid):
            break
        time.sleep(0.1)
    assert not is_running(pid)


def test_crash_is_reported():
    with pytest.raises(ParseError, match="could not be read"):
        run(crash, timeout=30)


def test_slow_latex_is_stopped(monkeypatch):
    monkeypatch.setattr(config, "PARSE_TIMEOUT", 3)
    text = r"\documentclass{a}\begin{document}\section{x}" + r"\[ " * 60_000
    with pytest.raises(ParseError, match="too long"):
        read_file(text.encode(), ".tex", "slow.tex")
    assert not parsing._slot.locked()


def test_busy(monkeypatch):
    monkeypatch.setattr(config, "PARSE_TIMEOUT", 0.1)
    with parsing._slot, pytest.raises(ParserBusy):
        read_file(b"x", ".tex", "x.tex")


def test_known_fields_are_used_for_the_passages():
    files = {"main.tex": r"\documentclass{a}\begin{document}\section{One} Some text here."}
    paper = read_project(files, "x", {"abstract_latex": "From arXiv.", "title": "T"})
    assert paper["title"] == "T"
    assert paper["passages"][0]["display"] == "From arXiv."
