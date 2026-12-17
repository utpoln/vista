"""Offline count of the LLM requests a run would issue: map requests missing from the cache, and an upper bound for
verify requests. No network access; the API key is not read.

usage: python scripts/count_pending_requests.py --pairs S:fresh --models openai/gpt-oss-120b,mistral-small:22b,llama3.1:8b
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from vista.inference.client import MindRouterClient  # noqa: E402
from vista.inference.prompts import mapping_messages  # noqa: E402
from vista.pairs import load_pairs  # noqa: E402
from vista.schema import Schema  # noqa: E402

CACHE = ROOT / "experiments/raw_outputs/llm_cache"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", required=True)
    ap.add_argument("--models", required=True)
    a = ap.parse_args()
    cfg = yaml.safe_load(open(ROOT / "configs/models.yaml"))
    mods = {m["id"]: m for m in cfg["models"]}
    pairs = load_pairs(a.pairs)
    tot_map = miss_map = 0
    chars = 0
    for m in a.models.split(","):
        params = dict(cfg["common_params"], **mods[m]["params"])
        for p in pairs:
            msgs = mapping_messages(Schema.from_dict(p["source"]), Schema.from_dict(p["target"]))
            key = MindRouterClient.key_for(m, msgs, dict(params, repeat_index=0))
            f = CACHE / m.replace("/", "_").replace(":", "-") / f"{key}.json"
            ok = f.exists() and json.loads(f.read_text()).get("status") == "ok"
            tot_map += 1
            miss_map += not ok
            chars += sum(len(x["content"]) for x in msgs)
    print(json.dumps({"pairs": len(pairs), "models": len(a.models.split(",")), "map_requests": tot_map,
                      "map_requests_not_cached_ok": miss_map, "verify_requests_upper_bound": tot_map,
                      "logical_requests_upper_bound": 2 * tot_map,
                      "approx_map_prompt_tokens_total": round(chars / 3.6)}, indent=1))


if __name__ == "__main__":
    main()
