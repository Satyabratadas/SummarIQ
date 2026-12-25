import pytest

from src import config


@pytest.fixture(autouse=True)
def no_real_settings(monkeypatch):
    """The tests never write to the online database of someone who loaded deployment/.env."""
    monkeypatch.setattr(config, "FEEDBACK_DB", "")
    monkeypatch.setattr(config, "LLM_FREE_PLAN", False)
