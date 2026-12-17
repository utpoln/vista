"""Repeatability of temperature-0 decoding: 3 repeats x 2 models on B+C held-out pairs.
Outputs results/statistics/repeatability.csv."""
import sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
from summarize import load, summarize
ROOT = Path(__file__).resolve().parents[1]
df = load(str(ROOT / "experiments/processed_outputs/repeat_decisions.csv"))
df["rep"] = df.method.str.extract(r"#r(\d)").fillna(0).astype(int)
df["base"] = df.method.str.replace(r"#r\d", "", regex=True)
d = df[df.base.isin(["llm", "llm_verify", "llm+vista"])]
s = summarize(d, by=("base", "model", "rep"))[["base", "model", "rep", "accuracy", "silent_err_rate", "coverage"]]
# agreement of final outputs across repeats
key = ["model", "base", "pair_id", "target"]
d = d.assign(out=d.final_source.fillna("∅") + "|" + d.outcome.astype(str))
agree = d.groupby(key).out.nunique().eq(1).groupby(["model", "base"]).mean().rename("output_agreement").reset_index()
r = s.groupby(["base", "model"]).agg(acc_min=("accuracy", "min"), acc_max=("accuracy", "max"),
                                     silent_min=("silent_err_rate", "min"), silent_max=("silent_err_rate", "max")).reset_index()
r = r.merge(agree, on=["model", "base"])
(ROOT / "results/statistics").mkdir(parents=True, exist_ok=True)
r.to_csv(ROOT / "results/statistics/repeatability.csv", index=False)
print(r.round(3).to_string())
