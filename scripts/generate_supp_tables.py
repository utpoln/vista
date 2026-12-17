"""Tables for Online Resource 1 (confirmatory supplement). Descriptive; reads only frozen analysis outputs.

Inputs : results/final/{per_cluster,inference_log}.csv, results/v2/confirmatory_IS*/{paired,summary}.csv
Outputs: manuscript/tables/tab_supp_{clusters,sens,inference}.tex
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
T = ROOT / "manuscript" / "tables"
f3 = lambda x: f"{x:.3f}".replace("-", "$-$")
pf = lambda p: f"{p:.4f}"

# ---- per-cluster counts
pc = pd.read_csv(ROOT / "results/final/per_cluster.csv")
rows = []
for ds in ("I", "S"):
    d = pc[pc.scope == ds]
    rows.append(f"\\multicolumn{{8}}{{l}}{{\\emph{{Dataset {ds}}}}}\\\\")
    for cl in sorted(d.cluster.unique()):
        g = d[d.cluster == cl].set_index("method")
        w = [int(g.loc[m, "wrong"]) for m in ("direct", "b8", "vista_v2")]
        ms = [int(g.loc[m, "missing_required"]) for m in ("direct", "b8", "vista_v2")]
        rows.append(f"{cl.replace('_', chr(92) + '_')} & {int(g.loc['direct', 'n'])} & " + " & ".join(map(str, w)) + " & " + " & ".join(map(str, ms)) + "\\\\")
    rows.append("\\midrule")
(T / "tab_supp_clusters.tex").write_text(
    "\\begin{tabular}{lrrrrrrr}\n\\toprule\n & & \\multicolumn{3}{c}{Wrong values written} & \\multicolumn{3}{c}{Required values missing}\\\\\n"
    "\\cmidrule(lr){3-5}\\cmidrule(lr){6-8}\nCluster & $n$ & Direct & B8 & VISTA v2 & Direct & B8 & VISTA v2\\\\\n\\midrule\n"
    + "\n".join(rows[:-1]) + "\n\\botrule\n\\end{tabular}\n")

# ---- sensitivity analyses (silent error rate differences)
runs = [("confirmatory_IS", "Primary (family clusters)"),
        ("confirmatory_IS_SECONDARY_sens_noWithheld", "Secondary: without 3 withheld \\textsc{no\\_match}"),
        ("confirmatory_IS_sens_pairclusters", "Pair-level clusters"),
        ("confirmatory_IS_sens_norescore", "Original no-output scoring"),
        ("confirmatory_IS_sens_noI04I06", "Without header-only meters I\\_04, I\\_06")]
rows = []
for d, lab in runs:
    p = pd.read_csv(ROOT / "results/v2" / d / "paired.csv")
    p = p[p.metric == "silent"]
    for ds in ("I", "S"):
        q = p[p.scope == ds].set_index("key")
        if q.empty:
            continue
        cells = []
        for k in ("vista_v2-direct", "vista_v2-b8"):
            r = q.loc[k]
            cells.append(f"{f3(r['diff'])} [{f3(r.lo)}, {f3(r.hi)}] & {pf(r.p_perm)}")
        rows.append(f"{lab} & {ds} & {int(q.iloc[0].pairs)} & " + " & ".join(cells) + "\\\\")
(T / "tab_supp_sens.tex").write_text(
    "\\begin{tabular}{llrlrlr}\n\\toprule\n & & & \\multicolumn{2}{c}{VISTA v2 $-$ direct} & \\multicolumn{2}{c}{VISTA v2 $-$ B8}\\\\\n"
    "\\cmidrule(lr){4-5}\\cmidrule(lr){6-7}\nAnalysis & Data & $K$ & $\\Delta$ silent [95\\% CI] & $p$ & $\\Delta$ silent [95\\% CI] & $p$\\\\\n\\midrule\n"
    + "\n".join(rows) + "\n\\botrule\n\\end{tabular}\n")

# ---- inference log
il = pd.read_csv(ROOT / "results/final/inference_log.csv")
rows = []
for (ds, m, st), g in il.groupby(["dataset", "model", "stage"]):
    rows.append(f"{ds} & {m.replace('_', chr(92) + '_')} & {st} & {len(g)} & {int((g.status == 'ok').sum())} & {int((~g.parse_ok.astype(bool)).sum())} & "
                f"{int(g.prompt_tokens.sum()):,} & {int(g.completion_tokens.sum()):,} & {g.latency_s.median():.1f}\\\\")
tot = il
rows.append("\\midrule")
rows.append(f"Total & & & {len(tot)} & {int((tot.status == 'ok').sum())} & {int((~tot.parse_ok.astype(bool)).sum())} & "
            f"{int(tot.prompt_tokens.sum()):,} & {int(tot.completion_tokens.sum()):,} & {tot.latency_s.median():.1f}\\\\")
(T / "tab_supp_inference.tex").write_text(
    "\\begin{tabular}{lllrrrrrr}\n\\toprule\nData & Model & Stage & Requests & HTTP ok & Unparseable & Prompt tok. & Compl.\\ tok. & Median s\\\\\n\\midrule\n"
    + "\n".join(rows) + "\n\\botrule\n\\end{tabular}\n")
print("ok", len(il), "requests")
