"""Independent recomputation of the principal results from the decision files, using only pandas and the
reference JSON (no vista.metrics / analysis.summarize code). Checks:
 (1) headline rates recomputed from row flags match results/numbers.json;
 (2) the row-level 'silent_error' flag equals emitted & not correct;
 (3) correspondence correctness re-derived from the reference files (gold sources vs final_source);
 (4) the frozen Dataset A abstention count.
Transformation correctness itself is graded by vista.metrics (probe evaluation) and is NOT re-derived here."""
import json, sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
N = json.loads((ROOT / "results/numbers.json").read_text())
B = lambda s: s.astype(str).eq("True")
ok = True


def check(name, got, macro, nd=3):
    global ok
    exp = N[macro]; g = f"{got:.{nd}f}"; same = g == exp
    ok &= same
    print(f"{'OK ' if same else 'DIFF'} {name:<38} recomputed {g:<7} manuscript \\n{macro}={exp}")


d = pd.read_csv(ROOT / "experiments/processed_outputs/test_decisions.csv", low_memory=False)
d = d[~d.method.str.contains("#r")]
p = pd.read_csv(ROOT / "experiments/processed_outputs/posthoc_pint.csv", low_memory=False)
for scope, ds in [("B", ["B"]), ("C", ["C"]), ("BC", ["B", "C"])]:
    for key, m, src in [("LLM", "llm", d), ("Vista", "llm+vista", d), ("TwoV", "llm+tv_pass", p)]:
        x = src[(src.dataset.isin(ds)) & (src.method == m)]
        check(f"{m} silent {scope}", (B(x.emitted) & ~B(x.correct)).mean(), f"Silent{key}{scope}")
        check(f"{m} accuracy {scope}", B(x.correct).mean(), f"Acc{key}{scope}")
x = p[p.dataset.isin(["B", "C"]) & (p.method == "llm+vista")]
vc = f"{100 * B(x.emitted).mean():.1f}\\%"; print(("OK " if vc == N["ValCovVistaBC"] else "DIFF"), "VISTA value-writing coverage BC", vc, N["ValCovVistaBC"]); ok &= vc == N["ValCovVistaBC"]
dc = f"{100 * (x.outcome != 'ABSTAIN').mean():.1f}\\%"; print(("OK " if dc == N["DecCovVistaBC"] else "DIFF"), "VISTA decision coverage BC", dc, N["DecCovVistaBC"]); ok &= dc == N["DecCovVistaBC"]
# (2) flag consistency
for name, f in [("test_decisions", d), ("posthoc_pint", p)]:
    bad = int((B(f.silent_error) != (B(f.emitted) & ~B(f.correct))).sum())
    print(("OK " if bad == 0 else "DIFF"), f"silent_error flag consistent in {name}: {bad} mismatches"); ok &= bad == 0
# (3) correspondence from reference files
gold = {}
for ds, fn in [("B", "dataset_b_gold.json"), ("C", "dataset_c_gold.json")]:
    for pid, tg in json.loads((ROOT / "data/ground_truth" / fn).read_text()).items():
        for t, v in tg.items():
            gold[(pid, t)] = set(v.get("sources") or [])
y = d[d.dataset.isin(["B", "C"])].copy()
gs = [gold.get((a, b)) for a, b in zip(y.pair_id, y.target)]
miss = sum(g is None for g in gs)
y["g"] = [g or set() for g in gs]
emit = B(y.emitted)
# protocol: an emitted value needs its source in the reference set; a withheld value (REJECT/NO_MATCH) is correct
# only if the reference has no match; ABSTAIN is never correct
corr_rederived = [(fs in g) if e else (len(g) == 0 and o != "ABSTAIN") for fs, g, e, o in zip(y.final_source, y.g, emit, y.outcome)]
agree = (pd.Series(corr_rederived, index=y.index) == B(y.corr_ok)).mean()
print(f"{'OK ' if agree > 0.999 and miss == 0 else 'DIFF'} correspondence re-derived from reference: agreement {agree:.4f}, unmatched targets {miss}")
ok &= agree > 0.999 and miss == 0
# (4) frozen Dataset A
fz = pd.read_csv(ROOT / "experiments/processed_outputs/test_decisions_frozen_code.csv", low_memory=False)
n = int(((fz.dataset == "A") & (fz.method == "llm+vista") & (fz.outcome == "ABSTAIN")).sum())
print(("OK " if str(n) == N["NAbstainFrozenA"] else "DIFF"), "frozen Dataset A abstentions", n, N["NAbstainFrozenA"]); ok &= str(n) == N["NAbstainFrozenA"]
print("ALL MATCH" if ok else "MISMATCHES FOUND"); sys.exit(0 if ok else 1)
