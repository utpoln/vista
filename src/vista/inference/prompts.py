"""Prompt construction and structured-output parsing. Prompt text is versioned in prompts/."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional

from ..schema import Mapping, Schema, Transform

PROMPT_DIR = Path(__file__).resolve().parents[3] / "prompts"


def _load(name: str) -> str:
    return (PROMPT_DIR / name).read_text()


def schema_payload(s: Schema) -> dict:
    return {"schema_id": s.schema_id, "description": s.description,
            "attributes": [a.visible_dict() for a in s.attributes]}


def mapping_messages(src: Schema, tgt: Schema) -> list[dict]:
    sys = _load("system_v1.txt")
    user = _load("map_v1.txt").replace("{SOURCE}", json.dumps(schema_payload(src), ensure_ascii=False, indent=1)) \
                              .replace("{TARGET}", json.dumps(schema_payload(tgt), ensure_ascii=False, indent=1))
    return [{"role": "system", "content": sys}, {"role": "user", "content": user}]


def verify_messages(src: Schema, tgt: Schema, initial_json: str) -> list[dict]:
    sys = _load("system_v1.txt")
    user = _load("verify_v1.txt").replace("{SOURCE}", json.dumps(schema_payload(src), ensure_ascii=False, indent=1)) \
                                 .replace("{TARGET}", json.dumps(schema_payload(tgt), ensure_ascii=False, indent=1)) \
                                 .replace("{INITIAL}", initial_json)
    return [{"role": "system", "content": sys}, {"role": "user", "content": user}]


def extract_json(text: Optional[str]) -> Optional[dict]:
    if not text:
        return None
    t = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", t, flags=re.S)
    cand = m.group(1) if m else None
    if cand is None:
        i, j = t.find("{"), t.rfind("}")
        if i < 0 or j <= i:
            return None
        cand = t[i:j + 1]
    def _arith(txt):
        # uniform lenient repair: numeric literal expressions such as 1/60 or 5.0/9.0 (no other code)
        num = r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?"
        def ev(m):
            a, op, b = float(m.group(2)), m.group(3), float(m.group(4))
            return m.group(1) + repr(a / b if op == "/" else a * b)
        return re.sub(rf"(:\s*)({num})\s*([/*])\s*({num})(?=\s*[,}}\]])", ev, txt)
    nocomma = re.sub(r",\s*([}\]])", r"\1", cand)
    for attempt in (cand, nocomma, _arith(nocomma)):
        try:
            return json.loads(attempt)
        except json.JSONDecodeError:
            continue
    return None


def parse_mappings(obj: Optional[dict], tgt: Schema, origin: str) -> tuple[list[Mapping], dict]:
    """Return one Mapping per target attribute (missing entries -> source None) and parse diagnostics."""
    diag = {"parsed": obj is not None, "n_entries": 0, "unknown_targets": 0, "missing_targets": 0, "malformed_entries": 0}
    by_t = {}
    if obj is not None:
        entries = obj.get("mappings") if isinstance(obj, dict) else None
        if isinstance(entries, list):
            for e in entries:
                if not isinstance(e, dict) or "target" not in e:
                    diag["malformed_entries"] += 1; continue
                t = str(e.get("target"))
                if tgt.get(t) is None:
                    diag["unknown_targets"] += 1; continue
                src = e.get("source")
                if isinstance(src, str) and src.strip().lower() in ("", "null", "none", "n/a"):
                    src = None
                try:
                    conf = float(e.get("confidence")) if e.get("confidence") is not None else None
                except (TypeError, ValueError):
                    conf = None
                alts = [str(a) for a in (e.get("alternatives") or []) if isinstance(a, (str,))][:3]
                by_t[t] = Mapping(t, src if src is None else str(src), Transform.from_any(e.get("transform")), conf, alts, origin)
                diag["n_entries"] += 1
    out = []
    for a in tgt.attributes:
        if a.name in by_t:
            out.append(by_t[a.name])
        else:
            diag["missing_targets"] += 1
            out.append(Mapping(a.name, None, Transform(), None, [], origin + ":missing"))
    return out, diag
