"""Non-LLM baselines and the conventional two-valued validator (B5).

All matchers see exactly the visible schema information (names, descriptions, units,
datatypes, sample values) and produce one Mapping per target with an identity transform
(they do not synthesise transformations).
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Optional

import numpy as np
from rapidfuzz import fuzz
from scipy.optimize import linear_sum_assignment

from ..schema import Attribute, Mapping, Schema, Transform
from ..metadata import extract_source_profile, extract_target_profile


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def attr_text(a: Attribute, with_desc: bool = True) -> str:
    parts = [a.name.replace("/", " ").replace("_", " ").replace(".", " ")]
    if a.type:
        parts.append(a.type.replace("_", " ").lower())
    if a.statistic:
        parts.append(a.statistic.lower())
    if a.subtype:
        parts.append(a.subtype.lower())
    if with_desc and a.description:
        parts.append(a.description)
    if a.unit:
        parts.append(a.unit)
    return " ".join(parts)


def _assign(sim: np.ndarray, src: Schema, tgt: Schema, thr: float, origin: str) -> list[Mapping]:
    r, c = linear_sum_assignment(-sim)
    chosen = {int(j): int(i) for i, j in zip(r, c)}  # target index -> source index
    out = []
    for j, a in enumerate(tgt.attributes):
        i = chosen.get(j)
        if i is not None and sim[i, j] >= thr:
            order = np.argsort(-sim[:, j])
            alts = [src.attributes[k].name for k in order[:3] if k != i][:2]
            out.append(Mapping(a.name, src.attributes[i].name, Transform(), float(sim[i, j]), alts, origin))
        else:
            out.append(Mapping(a.name, None, Transform(), float(sim[:, j].max()) if sim.size else 0.0, [], origin))
    return out


def exact_name(src: Schema, tgt: Schema) -> list[Mapping]:
    idx = {_norm(a.name): a.name for a in src.attributes}
    out = []
    for a in tgt.attributes:
        cands = [_norm(a.name), _norm(a.name.split("/")[-1])]
        s = next((idx[c] for c in cands if c in idx), None)
        out.append(Mapping(a.name, s, Transform(), 1.0 if s else 0.0, [], "exact"))
    return out


def lexical_sim(src: Schema, tgt: Schema) -> np.ndarray:
    S = np.zeros((len(src.attributes), len(tgt.attributes)))
    for i, s in enumerate(src.attributes):
        ts = attr_text(s).lower()
        for j, t in enumerate(tgt.attributes):
            S[i, j] = fuzz.token_set_ratio(ts, attr_text(t).lower()) / 100.0
    return S


def lexical(src: Schema, tgt: Schema, thr: float) -> list[Mapping]:
    return _assign(lexical_sim(src, tgt), src, tgt, thr, "lexical")


class Embedder:
    def __init__(self, cache_dir: str | Path, model: str = "Qwen/Qwen3-Embedding-8B"):
        self.model = model
        self.cache = Path(cache_dir); self.cache.mkdir(parents=True, exist_ok=True)

    def embed(self, texts: list[str]) -> np.ndarray:
        import requests
        from ..inference.client import _api_key, DEFAULT_BASE
        out, todo = [None] * len(texts), []
        for k, t in enumerate(texts):
            h = hashlib.sha256((self.model + "\n" + t).encode()).hexdigest()
            p = self.cache / f"{h}.json"
            if p.exists():
                out[k] = json.loads(p.read_text())
            else:
                todo.append((k, t, p))
        for b in range(0, len(todo), 32):
            chunk = todo[b:b + 32]
            for attempt in range(5):   # transient network/TLS errors: retry with backoff
                try:
                    r = requests.post(f"{DEFAULT_BASE}/embeddings", json={"model": self.model, "input": [t for _, t, _ in chunk]},
                                      headers={"Authorization": f"Bearer {_api_key()}"}, timeout=120)
                    r.raise_for_status()
                    break
                except requests.RequestException:
                    if attempt == 4:
                        raise
                    import time; time.sleep(5 * (attempt + 1))
            for (k, t, p), d in zip(chunk, r.json()["data"]):
                p.write_text(json.dumps(d["embedding"])); out[k] = d["embedding"]
        X = np.asarray(out, dtype=float)
        return X / np.linalg.norm(X, axis=1, keepdims=True)


def embedding_sim(src: Schema, tgt: Schema, emb: Embedder) -> np.ndarray:
    A = emb.embed([attr_text(a) for a in src.attributes])
    B = emb.embed([attr_text(a) for a in tgt.attributes])
    return A @ B.T


def embedding(src: Schema, tgt: Schema, emb: Embedder, thr: float) -> list[Mapping]:
    return _assign(embedding_sim(src, tgt, emb), src, tgt, thr, "embedding")


def cupid(src: Schema, tgt: Schema, thr: float = 0.0) -> list[Mapping]:
    """Valentine's Cupid implementation (schema-based) on column names with sample values."""
    import pandas as pd
    from valentine import valentine_match
    from valentine.algorithms import Cupid

    def df(s: Schema):
        cols = {}
        for a in s.attributes:
            vals = [v if not isinstance(v, list) else str(v[:3]) for v in (a.sample_values or [])][:3] or [None]
            cols[a.name] = pd.Series(vals + [None] * (3 - len(vals)))
        return pd.DataFrame(cols)
    res = valentine_match([df(src), df(tgt)], Cupid(th_accept=0.0), df_names=["source", "target"])
    best = {}
    for k, score in res.one_to_one_hungarian().items() if hasattr(res, "one_to_one_hungarian") else res.items():
        s_col, t_col = k.source_column, k.target_column
        if k.source_table != "source":
            s_col, t_col = t_col, s_col
        if score >= thr and (t_col not in best or score > best[t_col][1]):
            best[t_col] = (s_col, score)
    return [Mapping(a.name, best.get(a.name, (None, 0))[0], Transform(), best.get(a.name, (None, 0.0))[1], [], "cupid")
            for a in tgt.attributes]


def two_valued_validator(src: Schema, tgt: Schema, maps: list[Mapping]) -> list[tuple[str, Optional[str], dict]]:
    """B5: conventional schema-level validation. Checks datatype compatibility and, *when both
    units are documented and parseable*, physical-dimension equality. Missing metadata passes
    (closed-world). No transformation check, no repair, no abstention."""
    sp = {a.name: extract_source_profile(a, src.description or "") for a in src.attributes}
    tp = {a.name: extract_target_profile(a) for a in tgt.attributes}
    out = []
    for m in maps:
        if m.source is None:
            out.append(("NO_MATCH", None, m.transform.to_dict())); continue
        if m.source not in sp:
            out.append(("REJECT", None, None)); continue
        s, t = sp[m.source], tp[m.target]
        bad = False
        if s.dtype and t.dtype and s.dtype != t.dtype and not (t.dtype == "string" and s.dtype == "numeric"):
            bad = True
        if s.unit is not None and t.unit is not None and s.unit.dimensionality != t.unit.dimensionality:
            bad = True
        out.append(("REJECT", None, None) if bad else ("ACCEPT", m.source, m.transform.to_dict()))
    return out
