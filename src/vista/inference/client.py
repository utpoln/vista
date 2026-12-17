"""MindRouter (OpenAI-compatible) inference adapter with caching, retries and failure taxonomy.

Credentials are read at runtime from $MINDROUTER_API_KEY or ~/.mindrouter_key and are never
logged or written to disk. Every response (successful or not) is stored verbatim in the cache
directory keyed by a SHA-256 of (model, messages, parameters), so repeated experiments never
re-issue an identical request.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import requests

DEFAULT_BASE = "https://mindrouter.uidaho.edu/v1"


def _api_key() -> str:
    k = os.environ.get("MINDROUTER_API_KEY")
    if not k:
        p = Path("~/.mindrouter_key").expanduser()
        if p.exists():
            k = p.read_text().strip()
    if not k:
        raise RuntimeError("No MindRouter credentials: set MINDROUTER_API_KEY or create ~/.mindrouter_key")
    return k


@dataclass
class LLMResult:
    model: str
    content: Optional[str]
    status: str                  # ok | http_error | rate_limited | timeout | network_error | empty
    latency_s: float
    usage: dict
    error: Optional[str]
    cache_key: str
    cached: bool
    reasoning: Optional[str] = None


class MindRouterClient:
    def __init__(self, cache_dir: str | Path, base_url: str = DEFAULT_BASE, timeout: int = 300, max_retries: int = 4,
                 stream: bool = False):
        # stream=True only changes the transport (server-sent events) to avoid gateway time limits;
        # generation parameters and the cache key are unchanged.
        self.stream = stream
        self.base = base_url.rstrip("/")
        self.cache = Path(cache_dir)
        self.cache.mkdir(parents=True, exist_ok=True)
        self.timeout, self.max_retries = timeout, max_retries
        self._key = None

    @staticmethod
    def key_for(model: str, messages: list, params: dict) -> str:
        blob = json.dumps({"model": model, "messages": messages, "params": params}, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(blob.encode()).hexdigest()

    def _path(self, model: str, key: str) -> Path:
        d = self.cache / model.replace("/", "_").replace(":", "-")
        d.mkdir(parents=True, exist_ok=True)
        return d / f"{key}.json"

    def chat(self, model: str, messages: list, params: Optional[dict] = None, repeat_index: int = 0,
             use_cache: bool = True) -> LLMResult:
        params = dict(params or {})
        key = self.key_for(model, messages, dict(params, repeat_index=repeat_index))
        path = self._path(model, key)
        if use_cache and path.exists():
            rec = json.loads(path.read_text())
            if rec.get("status") == "ok":
                return LLMResult(model, rec.get("content"), "ok", rec.get("latency_s", 0.0), rec.get("usage", {}), None, key, True, rec.get("reasoning"))
        if self._key is None:
            self._key = _api_key()
        body = {"model": model, "messages": messages, **params}
        status, content, err, usage, latency, reasoning = "network_error", None, None, {}, 0.0, None
        for attempt in range(self.max_retries):
            t0 = time.time()
            try:
                if self.stream:
                    content, reasoning, usage, code, etext = self._stream(body)
                    latency = time.time() - t0
                    if code != 200:
                        status, err = "http_error", f"{code}: {etext[:300]}"
                        time.sleep(5 * (attempt + 1)); continue
                    status = "ok" if content and content.strip() else "empty"
                    err = None if status == "ok" else "empty content"
                    if status == "ok":
                        break
                    time.sleep(2); continue
                r = requests.post(f"{self.base}/chat/completions", json=body, timeout=self.timeout,
                                  headers={"Authorization": f"Bearer {self._key}", "Content-Type": "application/json"})
                latency = time.time() - t0
                if r.status_code == 429:
                    status, err = "rate_limited", r.text[:300]
                    time.sleep(10 * (attempt + 1)); continue
                if r.status_code >= 500:
                    status, err = "http_error", f"{r.status_code}: {r.text[:300]}"
                    time.sleep(5 * (attempt + 1)); continue
                if r.status_code != 200:
                    status, err = "http_error", f"{r.status_code}: {r.text[:500]}"
                    break
                j = r.json()
                msg = (j.get("choices") or [{}])[0].get("message", {}) or {}
                content = msg.get("content")
                reasoning = msg.get("reasoning_content") or msg.get("reasoning")
                usage = j.get("usage", {}) or {}
                status = "ok" if content and content.strip() else "empty"
                err = None if status == "ok" else "empty content"
                if status == "ok":
                    break
                time.sleep(2)
            except requests.Timeout:
                latency = time.time() - t0
                status, err = "timeout", f"timeout after {self.timeout}s"
            except requests.RequestException as e:
                latency = time.time() - t0
                status, err = "network_error", str(e)[:300]
                time.sleep(5 * (attempt + 1))
        rec = {"model": model, "params": params, "repeat_index": repeat_index, "status": status, "transport": "stream" if self.stream else "plain", "content": content,
               "reasoning": reasoning, "usage": usage, "latency_s": latency, "error": err,
               "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"), "messages_sha256": key}
        path.write_text(json.dumps(rec, ensure_ascii=False, indent=1))
        return LLMResult(model, content, status, latency, usage, err, key, False, reasoning)

    def _stream(self, body: dict):
        """POST with stream=True; concatenate delta content. Returns (content, reasoning, usage, http_code, error_text)."""
        b = dict(body, stream=True, stream_options={"include_usage": True})
        parts, rparts, usage = [], [], {}
        with requests.post(f"{self.base}/chat/completions", json=b, stream=True, timeout=self.timeout,
                           headers={"Authorization": f"Bearer {self._key}", "Content-Type": "application/json"}) as r:
            if r.status_code != 200:
                return None, None, {}, r.status_code, r.text
            for line in r.iter_lines(decode_unicode=True):
                if not line or not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    j = json.loads(data)
                except json.JSONDecodeError:
                    continue
                if j.get("usage"):
                    usage = j["usage"]
                for ch in j.get("choices") or []:
                    d = ch.get("delta") or {}
                    if d.get("content"):
                        parts.append(d["content"])
                    rc = d.get("reasoning_content") or d.get("reasoning")
                    if rc:
                        rparts.append(rc)
        return "".join(parts), ("".join(rparts) or None), usage, 200, ""
