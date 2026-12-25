import re
from collections import Counter
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse
from starlette.staticfiles import StaticFiles

from deployment import web
from src import app as api
from src import config, reviews, visitors


@pytest.fixture
def page(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<title>SummarIQ</title>")
    (tmp_path / "assets" / "app-1a2b.js").write_text("1")
    return StaticFiles(directory=tmp_path, html=True)


@pytest.fixture
def client(page, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "test.db"))
    return TestClient(web.Web(api.app, page))


@pytest.fixture
def seen(page):
    """A client whose API answers with the visitor it was told about."""
    async def echo(scope, receive, send):
        found = [v.decode() for k, v in scope["headers"] if k == b"x-summariq-visitor"]
        await JSONResponse({"visitors": found, "path": scope["path"]})(scope, receive, send)

    return TestClient(web.Web(echo, page), client=("10.0.0.9", 1))


def test_page_and_its_files(client):
    home = client.get("/?compare=1,2")
    assert "SummarIQ" in home.text and home.headers["cache-control"] == "no-cache"
    assert "default-src 'self'" in home.headers["content-security-policy"]
    assert "immutable" in client.get("/assets/app-1a2b.js").headers["cache-control"]
    missing = client.get("/assets/old.js")
    assert missing.status_code == 404 and missing.headers["cache-control"] == "no-cache"


@pytest.mark.parametrize("method, path", [
    ("GET", "/api/metrics"), ("GET", "/api//metrics"), ("GET", "/api/../metrics"),
    ("GET", "/api/%2e%2e/metrics"), ("GET", "/metrics"), ("GET", "/api/docs"),
    ("GET", "/api/openapi.json"), ("GET", "/api/"), ("POST", "/api/summarize-latex"),
    ("GET", "/../src/config.py"), ("GET", "/%2e%2e/%2e%2e/src/config.py"),
])
def test_the_rest_is_not_public(client, method, path):
    assert client.request(method, path).status_code == 404


def test_api_through_the_page(client):
    settings = client.get("/api/settings").json()
    assert settings.keys() == {"summarizer", "feedback_url", "max_upload_mb", "uses_google", "country_blocked", "checks_country"}
    assert settings["max_upload_mb"] == config.MAX_UPLOAD_MB
    assert client.post("/api/feedback", json={"rating": 5}).status_code == 200
    answer = client.post("/api/compare-arxiv", json={"first": "1412.6980", "second": "1711.05101"})
    assert answer.status_code == 200 and answer.json()["steps"]


def preflight(client, path, origin="https://example.org", method="POST"):
    return client.options(path, headers={
        "Origin": origin,
        "Access-Control-Request-Method": method,
        "Access-Control-Request-Headers": "content-type",
    })


def test_other_websites_may_ask_first(page):
    async def answer(scope, receive, send):
        raise AssertionError("not a real request")

    allowed = CORSMiddleware(
        answer, allow_origins=["https://example.org"], allow_methods=["GET", "POST"], allow_headers=["*"]
    )
    client = TestClient(web.Web(allowed, page))
    found = preflight(client, "/api/compare-arxiv")
    assert found.status_code == 200
    assert found.headers["access-control-allow-origin"] == "https://example.org"
    assert found.headers["access-control-allow-headers"] == "content-type"
    refused = preflight(client, "/api/compare-arxiv", origin="https://evil.example")
    assert refused.status_code == 400 and "access-control-allow-origin" not in refused.headers
    # What is not public stays hidden, and so does everything that is not such a question.
    assert preflight(client, "/api/metrics", method="GET").status_code == 404
    assert preflight(client, "/api/feedback", method="GET").status_code == 404
    assert client.options("/api/feedback").status_code == 404


def test_compose_passes_every_setting_on():
    root = Path(__file__).parent.parent
    documented = re.findall(r"^(SUMMARIQ_\w+)=", (root / ".env.example").read_text(), re.MULTILINE)
    compose = (root / "deployment" / "docker-compose.yml").read_text()
    assert documented
    assert [name for name in documented if f"{name}: ${{{name}:-" not in compose] == []


def test_visitor_cannot_choose_an_address(seen, monkeypatch):
    fake = {"X-SummarIQ-Visitor": "6.6.6.6", "X-Forwarded-For": "6.6.6.6"}
    answer = seen.post("/api/compare-arxiv", json={}, headers=fake).json()
    assert answer == {"visitors": ["10.0.0.9"], "path": "/compare-arxiv"}

    monkeypatch.setattr(web, "PROXIES", 1)
    lines = [("X-Forwarded-For", "6.6.6.6"), ("X-Forwarded-For", "192.0.2.7")]
    assert seen.post("/api/compare-arxiv", json={}, headers=lines).json()["visitors"] == ["192.0.2.7"]


def test_large_requests_are_refused_unread(seen, monkeypatch):
    monkeypatch.setattr(config, "MAX_UPLOAD_MB", 0)
    big = seen.post("/api/summarize", content=b"x" * (1024 * 1024 + 1))
    assert big.status_code == 413 and "larger than" in big.json()["detail"]
    assert seen.post("/api/summarize", content=iter([b"x"])).status_code == 411


def test_too_many_at_once(page):
    gate = web.Web(None, page)
    answers = []

    async def api_that_calls_again(scope, receive, send):
        # Still running, so each call inside it is one more at the same time.
        answers.append(TestClient(gate).post("/api/compare-arxiv", json={}).status_code)
        await JSONResponse({})(scope, receive, send)

    gate.api = api_that_calls_again
    assert TestClient(gate).post("/api/compare-arxiv", json={}).status_code == 200
    assert answers == [429, 200, 200]
    assert not gate.running

    gate.running = Counter({str(i): 1 for i in range(web.MAX_RUNNING)})
    assert TestClient(gate).post("/api/compare-arxiv", json={}).status_code == 503


def test_same_home_is_one_visitor():
    assert visitors.network("2001:db8:1:2::1") == visitors.network("2001:db8:1:2:ffff::9")


def test_ipv4_address_written_as_ipv6():
    assert visitors.network("::ffff:192.0.2.10") == visitors.network("192.0.2.10") == "192.0.2.10"
    assert visitors.network("::ffff:192.0.2.10") != visitors.network("::ffff:192.0.2.11")


@pytest.mark.parametrize("backend, key, url, on", [
    ("", "", "", False), ("", "key", "", True), ("", "", "http://t5", True), ("local", "", "", True),
])
def test_summarizer_is_hidden_without_a_model(client, monkeypatch, backend, key, url, on):
    monkeypatch.setattr(config, "CHOSEN_BACKEND", backend)
    monkeypatch.setattr(config, "LLM_API_KEY", key)
    monkeypatch.setattr(config, "MODEL_URL", url)
    assert client.get("/api/settings").json()["summarizer"] is on


@pytest.mark.parametrize("backend, key, url, google", [
    ("", "key", "https://generativelanguage.googleapis.com/v1beta/openai", True),
    ("llm", "", "https://generativelanguage.googleapis.com/v1beta/openai", True),
    ("", "key", "http://localhost:11434/v1", False),
    ("local", "key", "https://generativelanguage.googleapis.com/v1beta/openai", False),
    ("", "", "", False),
])
def test_privacy_note_names_google_only_when_it_is_used(client, monkeypatch, backend, key, url, google):
    monkeypatch.setattr(config, "CHOSEN_BACKEND", backend)
    monkeypatch.setattr(config, "LLM_API_KEY", key)
    monkeypatch.setattr(config, "LLM_URL", url)
    assert client.get("/api/settings").json()["uses_google"] is google


def test_feedback_goes_to_the_link_instead(client, monkeypatch):
    monkeypatch.setattr(config, "FEEDBACK_URL", "https://example.org/issues")
    monkeypatch.setattr(reviews, "save", lambda **review: pytest.fail("saved"))
    assert client.get("/api/settings").json()["feedback_url"] == "https://example.org/issues"
    assert client.post("/api/feedback", json={"rating": 5}).status_code == 404
