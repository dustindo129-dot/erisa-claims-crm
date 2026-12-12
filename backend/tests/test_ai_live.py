"""Exercise the real OpenAI-compatible HTTP path with a tiny mock server, so
the 'live LLM' branch (source == 'llm') is covered in CI, not just the fallback.
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from sqlalchemy import select

from app import models
from app.config import get_settings


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        self.rfile.read(length)
        resp = {
            "id": "chatcmpl-mock",
            "object": "chat.completion",
            "model": "mock-model",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": "LIVE SUMMARY OK"},
                    "finish_reason": "stop",
                }
            ],
        }
        data = json.dumps(resp).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):  # silence the test server
        pass


@pytest.fixture
def mock_llm(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), _Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("LLM_BASE_URL", f"http://127.0.0.1:{port}/v1")
    monkeypatch.setenv("LLM_MODEL", "mock-model")
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    get_settings.cache_clear()
    try:
        yield
    finally:
        srv.shutdown()
        get_settings.cache_clear()


def test_claim_summary_uses_live_llm(db, mock_llm):
    from app.ai import summaries

    claim = db.scalar(select(models.Claim))
    result = summaries.summarize_claim(db, claim)
    assert result["source"] == "llm"
    assert "LIVE SUMMARY OK" in result["text"]
    assert result["model"] == "mock-model"
