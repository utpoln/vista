"""Descriptive breakdowns of the final (Path C) confirmatory run. EXPLORATORY / descriptive only: it reuses the frozen
loaders of analysis/confirmatory_v2.py unchanged and does not test anything. Outputs under results/final/:
  per_cluster.csv     wrong / missing / written / correct counts per method x cluster (Dataset I: amendment-1 clusters)
  per_model.csv       the summary metrics per method x proposer model x scope
  inference_log.csv   request-level outcomes and token/latency totals from the two inference manifests
usage: .venv/bin/python -I analysis/final_descriptives.py"""
import json, sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))
import confirmatory_v2 as C  # noqa: E402  (frozen; functions reused, not modified)

OUT = ROOT / "results/final"; OUT.mkdir(parents=True, exist_ok=True)
P = ROOT / "experiments/processed_outputs"
files = {"v1": C.load(P / "final_IS_v1.csv", True), "v2": C.load(P / "final_IS_v2.csv", True)}
cl = {k: v for k, v in json.loads((ROOT / "data/fresh/industrial/clusters.json").read_text()).items() if not k.startswith("_")}
rows_c, rows_m = [], []
for key, (f, m) in C.method_map("llm").items():
    d = files[f][(files[f].method == m) & ~files[f].indeterminate]
    x = C.per_row(d)
    x["cluster"] = x.pair_id.map(lambda p: cl.get(p, p))
    x["scope"] = x.dataset
    for (sc, c), g in x.groupby(["scope", "cluster"]):
        rows_c.append({"scope": sc, "cluster": c, "method": key, "n": len(g), "wrong": int(g.wrong.sum()), "missing_required": int(g.missing_required.sum()),
                       "written": int(g.written.sum()), "correct": int(g.correct.sum()), "required": int(g.required.sum())})
    for (sc, mod), g in x.groupby(["scope", "model"]):
        rows_m.append({"scope": sc, "model": mod, "method": key, "n": len(g), **C.ratio_stats(g)})
pc = pd.DataFrame(rows_c); pc.to_csv(OUT / "per_cluster.csv", index=False)
pm = pd.DataFrame(rows_m); pm.to_csv(OUT / "per_model.csv", index=False)

log = []
for s in ("S", "I"):
    for l in (ROOT / f"experiments/logs/final_v2_{s}_manifest.jsonl").read_text().splitlines():
        r = json.loads(l)
        log.append({"dataset": s, "pair_id": r["pair_id"], "model": r["model"], "stage": r["stage"], "status": r["status"], "parse_ok": r["parse_ok"],
                    "cached": r["cached"], "latency_s": r["latency_s"], "prompt_tokens": r["usage"]["prompt_tokens"],
                    "completion_tokens": r["usage"]["completion_tokens"], "missing_targets": r.get("diag_missing_targets"),
                    "unknown_targets": r.get("diag_unknown_targets"), "malformed_entries": r.get("diag_malformed_entries")})
pd.DataFrame(log).to_csv(OUT / "inference_log.csv", index=False)

w = pc.pivot_table(index=["scope", "cluster"], columns="method", values="wrong").reset_index()
w["v2_minus_b8"] = w.vista_v2 - w.b8; w["v2_minus_direct"] = w.vista_v2 - w.direct
print(w[["scope", "cluster", "direct", "b8", "vista_v2", "v2_minus_b8", "v2_minus_direct"]].to_string(index=False))
print(pm[pm.method.isin(["direct", "b8", "vista_v2"])].pivot_table(index=["scope", "model"], columns="method", values="silent").round(3))
