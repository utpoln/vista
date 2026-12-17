"""Ollama / OpenAI-compatible backend adapter, tested against a mocked server (no real LLM).

What is verified: request format sent to the server, model-name mapping, absence of an API key
for Ollama, cache compatibility with the frozen evaluation script, error handling, the example
and the inference -> evaluation command line, all offline. A live Ollama server is NOT used.
"""
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from vista.inference.client import MindRouterClient          # noqa: E402
from vista.inference.prompts import mapping_messages          # noqa: E402
from vista.pairs import load_pairs                            # noqa: E402
from vista.schema import Schema                               # noqa: E402
from vista_backends.client import BackendClient, load_backend, study_params   # noqa: E402

PAIR = "B_ai4i"
MAPPING = {"mappings": [
    {"target": "Process/Temperature", "source": "Process temperature", "transform": {"op": "identity"}, "confidence": 0.9},
    {"target": "Spindle/RotaryVelocity", "source": "Rotational speed", "transform": {"op": "identity"}, "confidence": 0.9},
]}


class MockOllama(BaseHTTPRequestHandler):
    """Minimal stand-in for Ollama's OpenAI-compatible API (/v1/models, /v1/chat/completions)."""
    requests_seen: list = []
    script: list = []          # queued (status, body) answers; default: a valid mapping

    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        if self.path == "/v1/models":
            return self._send(200, {"object": "list", "data": [{"id": "llama3.1:8b", "object": "model"}]})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).requests_seen.append({"path": self.path, "headers": dict(self.headers), "body": body})
        if type(self).script:
            code, obj = type(self).script.pop(0)
            return self._send(code, obj)
        if body["model"] not in ("llama3.1:8b",):
            return self._send(404, {"error": {"message": f"model '{body['model']}' not found"}})
        content = "Here is the mapping:\n```json\n" + json.dumps(MAPPING) + "\n```"
        self._send(200, {"id": "x", "object": "chat.completion", "model": body["model"],
                         "choices": [{"index": 0, "message": {"role": "assistant", "content": content},
                                      "finish_reason": "stop"}],
                         "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150}})


@pytest.fixture()
def server():
    MockOllama.requests_seen, MockOllama.script = [], []
    srv = HTTPServer(("127.0.0.1", 0), MockOllama)
    th = threading.Thread(target=srv.serve_forever, daemon=True); th.start()
    yield f"http://127.0.0.1:{srv.server_port}/v1"
    srv.shutdown()


def _msgs():
    p = load_pairs(PAIR)[0]
    return mapping_messages(Schema.from_dict(p["source"]), Schema.from_dict(p["target"]))


def test_default_backend_is_ollama():
    b = load_backend()
    assert b.name == "ollama" and b.base_url == "http://localhost:11434/v1"
    assert b.default_model == "llama3.1:8b" and b.auth == "none"
    assert b.backend_model("openai/gpt-oss-120b") == "gpt-oss:120b"
    assert b.backend_model("mistral-small:22b") == "mistral-small:22b"


def test_mindrouter_backend_keeps_study_names():
    b = load_backend("mindrouter")
    assert b.base_url == "https://mindrouter.uidaho.edu/v1" and b.auth == "mindrouter"
    assert b.backend_model("openai/gpt-oss-120b") == "openai/gpt-oss-120b"


def test_request_format_and_no_key(server, tmp_path):
    c = BackendClient(load_backend("ollama", server, tmp_path))
    r = c.chat("llama3.1:8b", _msgs(), study_params("llama3.1:8b"))
    assert r.status == "ok" and not r.cached and "mappings" in r.content
    req = MockOllama.requests_seen[-1]
    assert req["path"] == "/v1/chat/completions"
    assert "Authorization" not in req["headers"] and "authorization" not in req["headers"]
    assert req["body"]["model"] == "llama3.1:8b"
    assert req["body"]["temperature"] == 0 and req["body"]["max_tokens"] == 6000
    assert req["body"]["messages"] == _msgs()


def test_model_name_mapping_and_cache_key(server, tmp_path):
    """gpt-oss is sent under Ollama's name but cached under the study id, with the frozen key."""
    MockOllama.script = [(200, {"choices": [{"message": {"content": "{\"mappings\": []}", "reasoning": "thinking"}}]})]
    c = BackendClient(load_backend("ollama", server, tmp_path))
    params = study_params("openai/gpt-oss-120b")
    assert params["reasoning_effort"] == "low"
    r = c.chat("openai/gpt-oss-120b", _msgs(), params)
    assert MockOllama.requests_seen[-1]["body"]["model"] == "gpt-oss:120b"
    assert r.reasoning == "thinking"
    key = MindRouterClient.key_for("openai/gpt-oss-120b", _msgs(), dict(params, repeat_index=0))
    rec = json.loads((tmp_path / "openai_gpt-oss-120b" / f"{key}.json").read_text())
    assert rec["backend"] == "ollama" and rec["backend_model"] == "gpt-oss:120b" and rec["status"] == "ok"


def test_cache_is_read_by_frozen_evaluate(server, tmp_path):
    c = BackendClient(load_backend("ollama", server, tmp_path))
    c.chat("llama3.1:8b", _msgs(), study_params("llama3.1:8b"))
    n = len(MockOllama.requests_seen)
    assert c.chat("llama3.1:8b", _msgs(), study_params("llama3.1:8b")).cached
    assert len(MockOllama.requests_seen) == n                     # served from cache
    import importlib.util
    spec = importlib.util.spec_from_file_location("evaluate_mod", ROOT / "scripts/evaluate.py")
    ev = importlib.util.module_from_spec(spec); spec.loader.exec_module(ev)
    ev.CACHE = tmp_path
    content, status = ev.cached_llm("llama3.1:8b", study_params("llama3.1:8b"), _msgs(), 0)
    assert status == "ok" and "Process temperature" in content


def test_errors(server, tmp_path):
    b = load_backend("ollama", server, tmp_path)
    c = BackendClient(b, max_retries=2, retry_wait=0)
    MockOllama.script = [(500, {"error": "busy"})]                 # one server error, then success
    assert c.chat("llama3.1:8b", _msgs(), {"temperature": 0}).status == "ok"
    MockOllama.script = [(200, {"choices": [{"message": {"content": ""}}]})] * 2
    r = c.chat("llama3.1:8b", _msgs(), {"temperature": 0.1})
    assert r.status == "empty"
    r = c.chat("mistral-small:22b", _msgs(), study_params("mistral-small:22b"))   # not pulled on the mock
    assert r.status == "http_error" and "ollama pull mistral-small:22b" in r.error
    with pytest.raises(KeyError):
        b.backend_model("qwen/qwen3.5-122b")                     # not configured for Ollama
    down = BackendClient(load_backend("ollama", "http://127.0.0.1:9/v1", tmp_path / "d"), max_retries=1, retry_wait=0)
    r = down.chat("llama3.1:8b", _msgs(), {"temperature": 0})
    assert r.status == "network_error" and "ollama serve" in r.error


def _run(args, tmp_path, **env):
    e = dict(os.environ, **env); e.pop("VISTA_VERSION", None) if "VISTA_VERSION" not in env else None
    return subprocess.run([sys.executable] + args, cwd=ROOT, env=e, capture_output=True, text=True, timeout=600)


def test_check_command(server):
    r = _run(["-m", "vista_backends", "check", "--base-url", server], None)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "llama3.1:8b" in r.stdout and "default model available" in r.stdout
    assert "ollama pull gpt-oss:120b" in r.stdout


def test_example_end_to_end(server, tmp_path):
    r = _run(["examples/ollama_example.py", "--base-url", server, "--cache-dir", str(tmp_path)], tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "ACCEPT_REPAIRED" in r.stdout                           # Kelvin source repaired to the Celsius target
    assert "LLM + VISTA v2" in r.stdout


def test_infer_then_evaluate_cli(server, tmp_path):
    cache = tmp_path / "cache"
    r = _run(["-m", "vista_backends", "infer", "--base-url", server, "--cache-dir", str(cache),
              "--pairs", PAIR, "--run", "pytest_mock"], tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert len(MockOllama.requests_seen) == 2                      # mapping + self-verification
    (ROOT / "experiments/logs/pytest_mock_manifest.jsonl").unlink(missing_ok=True)
    out = tmp_path / "dec.csv"
    r = _run(["-m", "vista_backends", "evaluate", "--cache-dir", str(cache), "--pairs", PAIR, "--v2", "--out", str(out)],
             tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    import pandas as pd
    d = pd.read_csv(out)
    llm = d[(d.method == "llm+vista_v2") & (d.model == "llama3.1:8b")]
    assert len(llm) > 0
    row = llm[llm.target == "Process/Temperature"].iloc[0]
    assert row.outcome == "ACCEPT_REPAIRED"
