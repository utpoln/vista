"""OpenAI-compatible chat client for local (Ollama) or institutional (MindRouter) inference.

Responses are cached in the same format, and under the same cache key, as the frozen client
(vista.inference.client.MindRouterClient). The key uses the study's model identifier, not the
backend's model name, so scripts/evaluate.py reads responses from any backend unchanged.
The backend and the name sent to it are recorded in every cache entry.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import requests
import yaml

from vista.inference.client import LLMResult, MindRouterClient

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path(__file__).with_name("backends.yaml")


@dataclass
class Backend:
    name: str
    base_url: str
    auth: str
    cache_dir: Path
    default_model: str
    models: dict = field(default_factory=dict)   # study id -> backend model name

    def backend_model(self, study_id: str) -> str:
        if study_id not in self.models:
            raise KeyError(f"model {study_id!r} is not configured for backend {self.name!r}; "
                           f"available: {', '.join(self.models)}")
        return self.models[study_id]

    def headers(self) -> dict:
        h = {"Content-Type": "application/json"}
        if self.auth == "mindrouter":
            from vista.inference.client import _api_key   # reads $MINDROUTER_API_KEY or ~/.mindrouter_key
            h["Authorization"] = f"Bearer {_api_key()}"
        return h


def load_backend(name: Optional[str] = None, base_url: Optional[str] = None,
                 cache_dir: Optional[str | Path] = None) -> Backend:
    """Backend by name (default: $VISTA_BACKEND, else 'ollama'). $VISTA_BASE_URL overrides the URL."""
    cfg = yaml.safe_load(CONFIG.read_text())
    name = name or os.environ.get("VISTA_BACKEND") or cfg["default"]
    if name not in cfg["backends"]:
        raise SystemExit(f"unknown backend {name!r}; choose one of: {', '.join(cfg['backends'])}")
    b = cfg["backends"][name]
    models = b["models"]
    if models == "same":
        study = yaml.safe_load((ROOT / "configs/models.yaml").read_text())
        models = {m["id"]: m["id"] for m in study["models"]}
    url = base_url or os.environ.get("VISTA_BASE_URL") or b["base_url"]
    cdir = Path(cache_dir) if cache_dir else ROOT / b["cache_dir"]
    return Backend(name, url.rstrip("/"), b["auth"], cdir, b["default_model"], dict(models))


def study_params(study_id: str) -> dict:
    """Generation parameters of the study (configs/models.yaml): common parameters plus per-model ones."""
    cfg = yaml.safe_load((ROOT / "configs/models.yaml").read_text())
    mods = {m["id"]: m for m in cfg["models"]}
    if study_id not in mods:
        raise KeyError(f"{study_id!r} is not a study model (configs/models.yaml)")
    return dict(cfg["common_params"], **mods[study_id]["params"])


class BackendClient:
    """Drop-in replacement for MindRouterClient.chat() that talks to any configured backend."""

    def __init__(self, backend: Backend, timeout: int = 600, max_retries: int = 3, retry_wait: float = 5.0):
        self.backend = backend
        self.cache = Path(backend.cache_dir)
        self.cache.mkdir(parents=True, exist_ok=True)
        self.timeout, self.max_retries, self.retry_wait = timeout, max_retries, retry_wait
        self._headers = None

    key_for = staticmethod(MindRouterClient.key_for)

    def _path(self, model: str, key: str) -> Path:
        d = self.cache / model.replace("/", "_").replace(":", "-")
        d.mkdir(parents=True, exist_ok=True)
        return d / f"{key}.json"

    def list_models(self) -> list[str]:
        r = requests.get(f"{self.backend.base_url}/models", headers=self._get_headers(), timeout=30)
        r.raise_for_status()
        return [m.get("id") for m in r.json().get("data", [])]

    def _get_headers(self) -> dict:
        if self._headers is None:
            self._headers = self.backend.headers()
        return self._headers

    def chat(self, model: str, messages: list, params: Optional[dict] = None, repeat_index: int = 0,
             use_cache: bool = True) -> LLMResult:
        """model: the study model id (cache key); the request uses the backend's name for it."""
        params = dict(params or {})
        key = self.key_for(model, messages, dict(params, repeat_index=repeat_index))
        path = self._path(model, key)
        if use_cache and path.exists():
            rec = json.loads(path.read_text())
            if rec.get("status") == "ok":
                return LLMResult(model, rec.get("content"), "ok", rec.get("latency_s", 0.0), rec.get("usage", {}),
                                 None, key, True, rec.get("reasoning"))
        sent = self.backend.backend_model(model)
        body = {"model": sent, "messages": messages, **params}
        status, content, err, usage, latency, reasoning = "network_error", None, None, {}, 0.0, None
        for attempt in range(self.max_retries):
            t0 = time.time()
            try:
                r = requests.post(f"{self.backend.base_url}/chat/completions", json=body, timeout=self.timeout,
                                  headers=self._get_headers())
                latency = time.time() - t0
                if r.status_code == 429 or r.status_code >= 500:
                    status = "rate_limited" if r.status_code == 429 else "http_error"
                    err = f"{r.status_code}: {r.text[:300]}"
                    time.sleep(self.retry_wait * (attempt + 1)); continue
                if r.status_code != 200:
                    status, err = "http_error", f"{r.status_code}: {r.text[:500]}"
                    if r.status_code == 404 and self.backend.name == "ollama":
                        err += f" (is the model pulled? run: ollama pull {sent})"
                    break
                msg = ((r.json().get("choices") or [{}])[0].get("message") or {})
                content = msg.get("content")
                reasoning = msg.get("reasoning_content") or msg.get("reasoning")
                usage = r.json().get("usage", {}) or {}
                status = "ok" if content and content.strip() else "empty"
                err = None if status == "ok" else "empty content"
                if status == "ok":
                    break
            except requests.Timeout:
                latency = time.time() - t0
                status, err = "timeout", f"timeout after {self.timeout}s"
            except requests.ConnectionError as e:
                latency = time.time() - t0
                status, err = "network_error", f"cannot reach {self.backend.base_url} ({str(e)[:120]})"
                if self.backend.name == "ollama":
                    err += "; is the server running? start it with: ollama serve"
                break
            except requests.RequestException as e:
                latency = time.time() - t0
                status, err = "network_error", str(e)[:300]
                time.sleep(self.retry_wait * (attempt + 1))
        rec = {"model": model, "params": params, "repeat_index": repeat_index, "status": status, "transport": "plain",
               "content": content, "reasoning": reasoning, "usage": usage, "latency_s": latency, "error": err,
               "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"), "messages_sha256": key,
               "backend": self.backend.name, "backend_model": sent}
        path.write_text(json.dumps(rec, ensure_ascii=False, indent=1))
        return LLMResult(model, content, status, latency, usage, err, key, False, reasoning)
