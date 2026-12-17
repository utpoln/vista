"""Exploratory: dataset S, non-LLM proposers, silent errors and value coverage by latent-world tag (a decision can carry
several tags). Reads results/v2/S_offline/*_decisions.csv; writes results/v2/S_offline/by_tag.csv."""
import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
ref = json.loads((ROOT / "data/fresh/synthetic/reference.json").read_text())
tags = {(p, t): g.get("tags", []) for p, tg in ref.items() for t, g in tg.items()}
d = pd.concat([pd.read_csv(ROOT / "results/v2/S_offline/S_v1_decisions.csv").query("method=='lexical+vista'"),
               pd.read_csv(ROOT / "results/v2/S_offline/S_v2_decisions.csv").query("method in ['lexical','lexical+vista_v2','lexical+tv_pass_v2']")])
d["silent_error"] = d.silent_error.astype(str).str.lower().eq("true")
d["emitted"] = d.emitted.astype(str).str.lower().eq("true")
d["correct"] = d.correct.astype(str).str.lower().eq("true")
rows = []
for (p, t), tg in tags.items():
    for tag in tg:
        for _, r in d[(d.pair_id == p) & (d.target == t)].iterrows():
            rows.append({"tag": tag, "method": r.method, "silent": r.silent_error, "written": r.emitted, "correct": r.correct})
x = pd.DataFrame(rows).groupby(["tag", "method"]).agg(n=("silent", "size"), silent=("silent", "mean"),
                                                       written=("written", "mean"), correct=("correct", "mean")).round(3)
x.to_csv(ROOT / "results/v2/S_offline/by_tag.csv")
print(x.unstack("method")["silent"].to_string())
