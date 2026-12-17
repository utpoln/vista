"""Run LLM mapping (B3) and self-verification (B4) over a set of schema pairs.

Resumable: every request is cached by content hash; re-running only issues missing requests.
Writes a manifest line per request to experiments/logs/<run>_manifest.jsonl.

usage: python scripts/run_inference.py --run pilot --pairs pilot [--models m1,m2] [--repeats 1] [--workers 8]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from vista.inference.client import MindRouterClient  # noqa: E402
from vista.inference.prompts import mapping_messages, verify_messages, extract_json, parse_mappings  # noqa: E402
from vista.schema import Schema  # noqa: E402
from vista.pairs import load_pairs  # noqa: E402

CACHE = ROOT / "experiments/raw_outputs/llm_cache"


def run_one(client, model, mparams, pair, repeat):
    src, tgt = Schema.from_dict(pair["source"]), Schema.from_dict(pair["target"])
    rows = []
    msgs = mapping_messages(src, tgt)
    r1 = client.chat(model, msgs, mparams, repeat_index=repeat)
    obj = extract_json(r1.content) if r1.status == "ok" else None
    _, diag = parse_mappings(obj, tgt, "llm")
    rows.append({"pair_id": pair["pair_id"], "model": model, "stage": "map", "repeat": repeat, "cache_key": r1.cache_key,
                 "status": r1.status, "parse_ok": obj is not None, "latency_s": round(r1.latency_s, 2), "usage": r1.usage,
                 "cached": r1.cached, "error": r1.error, **{f"diag_{k}": v for k, v in diag.items()}})
    if obj is not None:
        vmsgs = verify_messages(src, tgt, json.dumps(obj, ensure_ascii=False))
        r2 = client.chat(model, vmsgs, mparams, repeat_index=repeat)
        obj2 = extract_json(r2.content) if r2.status == "ok" else None
        _, d2 = parse_mappings(obj2, tgt, "llm_verify")
        rows.append({"pair_id": pair["pair_id"], "model": model, "stage": "verify", "repeat": repeat, "cache_key": r2.cache_key,
                     "status": r2.status, "parse_ok": obj2 is not None, "latency_s": round(r2.latency_s, 2), "usage": r2.usage,
                     "cached": r2.cached, "error": r2.error, **{f"diag_{k}": v for k, v in d2.items()}})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--pairs", required=True, help="split selector, see vista.pairs.load_pairs")
    ap.add_argument("--models", default=None)
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--stream", action="store_true", help="SSE transport (avoids gateway time limits); same cache key")
    a = ap.parse_args()
    cfg = yaml.safe_load(open(ROOT / "configs/models.yaml"))
    mods = {m["id"]: m for m in cfg["models"]}
    sel = a.models.split(",") if a.models else list(mods)
    pairs = load_pairs(a.pairs)
    client = MindRouterClient(CACHE, cfg["base_url"], stream=a.stream)
    log = ROOT / f"experiments/logs/{a.run}_manifest.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    jobs = [(m, p, r) for m in sel for p in pairs for r in range(a.repeats)]
    print(f"{len(jobs)} jobs ({len(sel)} models x {len(pairs)} pairs x {a.repeats} repeats)", flush=True)
    t0 = time.time(); done = 0
    with ThreadPoolExecutor(a.workers) as ex, open(log, "a") as fh:
        futs = {ex.submit(run_one, client, m, dict(cfg["common_params"], **mods[m]["params"]), p, r): (m, p["pair_id"], r) for m, p, r in jobs}
        for f in as_completed(futs):
            m, pid, r = futs[f]
            try:
                rows = f.result()
            except Exception as e:  # noqa: BLE001 - record and continue
                rows = [{"pair_id": pid, "model": m, "stage": "map", "repeat": r, "status": "exception", "error": str(e)[:300]}]
            for row in rows:
                fh.write(json.dumps(row) + "\n")
            fh.flush(); done += 1
            if done % 10 == 0 or done == len(jobs):
                print(f"  {done}/{len(jobs)} done, {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
