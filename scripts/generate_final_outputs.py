"""Confirmatory (Path C, Amendment 2 rev2) manuscript outputs, computed only from the frozen analysis outputs:
  results/v2/confirmatory_IS*/            (scripts/run_final_validation.sh analyze "I,S")
  results/final/{per_cluster,per_model,inference_log}.csv   (analysis/final_descriptives.py, descriptive)
Writes manuscript/numbers_final.tex (macros \\F...), manuscript/tables/tab_confirm_*.tex, results/figures/fig9-11 (+ manuscript copies)
and results/final/numbers_final.json. No number in the confirmatory sections is typed by hand.
usage: .venv/bin/python -I scripts/generate_final_outputs.py"""
import json
import re, shutil
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "results/v2/confirmatory_IS"; RF = ROOT / "results/final"; MS = ROOT / "manuscript"; FIG = ROOT / "results/figures"
H = pd.read_csv(R / "primary_hypotheses.csv"); S = pd.read_csv(R / "summary.csv"); P = pd.read_csv(R / "paired.csv")
CO = pd.read_csv(R / "costs.csv"); BE = pd.read_csv(R / "break_even.csv")
HW = pd.read_csv(ROOT / "results/v2/confirmatory_IS_SECONDARY_sens_noWithheld/primary_hypotheses.csv")
SENS = {k: pd.read_csv(ROOT / f"results/v2/confirmatory_IS_{k}/paired.csv") for k in ("sens_pairclusters", "sens_norescore", "sens_noI04I06")}
PC = pd.read_csv(RF / "per_cluster.csv"); PM = pd.read_csv(RF / "per_model.csv"); LOG = pd.read_csv(RF / "inference_log.csv")
N = {}


def put(k, v, f="{:.3f}"):
    N[k] = v if isinstance(v, str) else f.format(v)


def p_fmt(p):
    return f"{p:.4f}"


# ---------------------------------------------------------------- inference
for ds in ("S", "I"):
    g = LOG[LOG.dataset == ds]
    put(f"FReq{ds}", len(g), "{:d}"); put(f"FMap{ds}", int((g.stage == "map").sum()), "{:d}"); put(f"FVer{ds}", int((g.stage == "verify").sum()), "{:d}")
    put(f"FOk{ds}", int((g.status == "ok").sum()), "{:d}"); put(f"FParseFail{ds}", int((~g.parse_ok.astype(bool)).sum()), "{:d}")
    put(f"FTok{ds}", int(g.prompt_tokens.sum() + g.completion_tokens.sum()), "{:,d}"); put(f"FLat{ds}", g.latency_s.sum() / 60, "{:.0f}")
put("FReqAll", len(LOG), "{:d}"); put("FParseFailAll", int((~LOG.parse_ok.astype(bool)).sum()), "{:d}")
put("FTokAll", int(LOG.prompt_tokens.sum() + LOG.completion_tokens.sum()), "{:,d}")

# ---------------------------------------------------------------- summaries
key = {"direct": "Direct", "b8minus": "BeightMinus", "b8": "Beight", "vista_v1": "Vone", "vista_v2": "Vtwo", "vista_v2_dimensional": "Vdim"}
for _, r in S.iterrows():
    k = f"F{r.scope}{key[r.key]}"
    for m, nm in [("silent", "Sil"), ("completeness", "Compl"), ("value_cov", "ValCov"), ("accuracy", "Acc"), ("sel_risk", "SelRisk"), ("missing", "Miss")]:
        put(f"{k}{nm}", r[m]); put(f"{k}{nm}Lo", r[f"{m}_lo"]); put(f"{k}{nm}Hi", r[f"{m}_hi"])
    put(f"{k}N", int(r.decisions), "{:d}"); put(f"{k}Pairs", int(r.pairs), "{:d}")
    put(f"{k}CellCorr", r.cell_correct_per_expected); put(f"{k}CellWrong", r.cell_wrong_per_expected); put(f"{k}CellMiss", r.cell_missing_per_expected)
    put(f"{k}CellSpur", r.cell_spurious_per_expected)
for ds in ("I", "S"):
    s = S[S.scope == ds].set_index("key")
    put(f"F{ds}RRdirect", s.loc["vista_v2", "silent"] / s.loc["direct", "silent"], "{:.2f}")
    put(f"F{ds}RRbeight", s.loc["vista_v2", "silent"] / s.loc["b8", "silent"], "{:.2f}")
    put(f"F{ds}RedPctDirect", f"{100 * (1 - s.loc['vista_v2', 'silent'] / s.loc['direct', 'silent']):.0f}\\%")
# ---------------------------------------------------------------- hypotheses
hk = {("H1", "I"): "HoneI", ("H2", "I"): "HtwoI", ("H1", "S"): "HoneS", ("H2", "S"): "HtwoS"}
for _, r in H.iterrows():
    k = "F" + hk[(r.hypothesis, r.scope)]
    put(f"{k}Diff", r["diff"]); put(f"{k}Lo", r.lo); put(f"{k}Hi", r.hi); put(f"{k}P", p_fmt(r.p_perm)); put(f"{k}PHolm", p_fmt(r.p_holm))
    put(f"{k}Sup", "supported" if r.supported else "not supported"); put(f"{k}K", int(r.pairs), "{:d}")
for _, r in HW.iterrows():
    k = "FW" + hk[(r.hypothesis, r.scope)]
    put(f"{k}Diff", r["diff"]); put(f"{k}PHolm", p_fmt(r.p_holm)); put(f"{k}Sup", "supported" if r.supported else "not supported")
material = any((H.set_index(["hypothesis", "scope"]).loc[(h, "I"), "supported"] != HW.set_index(["hypothesis", "scope"]).loc[(h, "I"), "supported"]) or
               (np.sign(H.set_index(["hypothesis", "scope"]).loc[(h, "I"), "diff"]) != np.sign(HW.set_index(["hypothesis", "scope"]).loc[(h, "I"), "diff"])) for h in ("H1", "H2"))
put("FWMaterial", "material" if material else "not material")
put("FWN", int(S[(S.scope == "I") & (S.key == "direct")].decisions.iloc[0] - 9), "{:d}")
# resolution of H2-I: clusters with a non-zero difference
pc = PC.pivot_table(index=["scope", "cluster"], columns="method", values="wrong").reset_index()
for ds in ("I", "S"):
    d = pc[pc.scope == ds]; dv = (d.vista_v2 - d.b8)
    put(f"F{ds}BeightNonzero", int((dv != 0).sum()), "{:d}"); put(f"F{ds}BeightFavV", int((dv < 0).sum()), "{:d}"); put(f"F{ds}BeightFavB", int((dv > 0).sum()), "{:d}")
    put(f"F{ds}PminBeight", 2 / 2 ** int((dv != 0).sum()), "{:.4f}")
    dd = (d.vista_v2 - d.direct); put(f"F{ds}DirectFavV", int((dd < 0).sum()), "{:d}"); put(f"F{ds}DirectFavD", int((dd > 0).sum()), "{:d}")
    put(f"F{ds}K", len(d), "{:d}")
# paired secondary metrics
for _, r in P.iterrows():
    if r.key in ("vista_v2-direct", "vista_v2-b8", "vista_v2-vista_v1", "b8-direct"):
        k = f"F{r.scope}{''.join(w.capitalize() for w in r.key.replace('_', '').replace('-', ' ').split()).replace('2', 'two').replace('1', 'one').replace('8', 'eight')}{r.metric.replace('_', '').capitalize()}"
        put(f"{k}D", r["diff"]); put(f"{k}Lo", r.lo); put(f"{k}Hi", r.hi)
        if not np.isnan(r.p_perm):
            put(f"{k}P", p_fmt(r.p_perm))
for _, r in BE.iterrows():
    if r.key in ("vista_v2-direct", "vista_v2-b8"):
        k = f"F{r.scope}BE{'Direct' if r.key.endswith('direct') else 'Beight'}"
        put(k, r.break_even, "{:.2f}"); put(f"{k}Lo", r.lo, "{:.2f}"); put(f"{k}Hi", r.hi if np.isfinite(r.hi) else np.inf, "{:.2f}")
for ds in ("I", "S"):
    c = CO[(CO.scope == ds) & (CO.key == "vista_v2-b8") & (CO.c_w_over_c_m == 3.0)].iloc[0]
    put(f"F{ds}CostThreeBeight", c["diff"]); put(f"F{ds}CostThreeBeightLo", c.lo); put(f"F{ds}CostThreeBeightHi", c.hi)
    c = CO[(CO.scope == ds) & (CO.key == "vista_v2-b8") & (CO.c_w_over_c_m == 10.0)].iloc[0]
    put(f"F{ds}CostTenBeight", c["diff"]); put(f"F{ds}CostTenBeightLo", c.lo); put(f"F{ds}CostTenBeightHi", c.hi)
for name, d in SENS.items():
    for ds in ("I", "S"):
        for kk, lab in (("vista_v2-direct", "Direct"), ("vista_v2-b8", "Beight")):
            q = d[(d.scope == ds) & (d.key == kk) & (d.metric == "silent")]
            if len(q):
                nm = {"sens_pairclusters": "Pc", "sens_norescore": "Nr", "sens_noI04I06": "Nm"}[name]
                put(f"FSens{nm}{ds}{lab}D", q["diff"].iloc[0]); put(f"FSens{nm}{ds}{lab}P", p_fmt(q.p_perm.iloc[0]))
pm = PM[PM.method.isin(["direct", "b8", "vista_v2"])].pivot_table(index=["scope", "model"], columns="method", values="silent")
for ds in ("I", "S"):
    put(f"F{ds}ModelsVtwoBelowDirect", int((pm.loc[ds].vista_v2 < pm.loc[ds].direct).sum()), "{:d}")
    put(f"F{ds}ModelsVtwoBelowBeight", int((pm.loc[ds].vista_v2 < pm.loc[ds].b8).sum()), "{:d}")

# ---------------------------------------------------------------- write macros
lines = ["% Generated by scripts/generate_final_outputs.py from results/v2/confirmatory_IS* -- do not edit by hand."]
for k, v in N.items():
    assert k.isalpha(), k
    tv = ("\\ensuremath{-}" + str(v)[1:]) if isinstance(v, str) and re.fullmatch(r"-[0-9.]+", v) else v
    lines.append(f"\\newcommand{{\\{k}}}{{{tv}}}")
(MS / "numbers_final.tex").write_text("\n".join(lines) + "\n")
(RF / "numbers_final.json").write_text(json.dumps(N, indent=1) + "\n")

# ---------------------------------------------------------------- tables
f3 = lambda x: f"{x:.3f}"
rows = []
lab = {"H1": "vs.\\ direct LLM", "H2": "vs.\\ B8"}
for _, r in H.iterrows():
    w = HW.set_index(["hypothesis", "scope"]).loc[(r.hypothesis, r.scope)]
    rows.append(f"{r.hypothesis}-{r.scope} & {lab[r.hypothesis]} & {int(r.pairs)} & ${f3(r['diff'])}$ & [${f3(r.lo)}$, ${f3(r.hi)}$] & {p_fmt(r.p_perm)} & {p_fmt(r.p_holm)} & "
                f"{'yes' if r.supported else 'no'} & {p_fmt(w.p_holm)} ({'yes' if w.supported else 'no'})\\\\")
(MS / "tables/tab_confirm_hyp.tex").write_text(
    "\\begin{tabular*}{\\textwidth}{@{\\extracolsep\\fill}llrrlrrlr}\n\\toprule\nTest & Comparison & $K$ & $\\Delta$ silent & 95\\% CI & $p$ & $p_{\\mathrm{Holm}}$ & Supp. & Sec.\\\\\n\\midrule\n"
    + "\n".join(rows) + "\n\\botrule\n\\end{tabular*}\n")
order = ["direct", "b8minus", "b8", "vista_v1", "vista_v2", "vista_v2_dimensional"]
nm = {"direct": "Direct LLM", "b8minus": "B8$^-$", "b8": "B8", "vista_v1": "VISTA v1",
      "vista_v2": "VISTA v2", "vista_v2_dimensional": "VISTA v2 dim.$^\\dagger$"}
rows = []
for ds, title in (("I", "Dataset I (industrial, real documentation)"), ("S", "Dataset S (synthetic)")):
    s = S[S.scope == ds].set_index("key")
    rows.append(f"\\multicolumn{{6}}{{l}}{{\\emph{{{title}; {int(s.loc['direct', 'decisions'])} decisions, {int(s.loc['direct', 'pairs'])} clusters}}}}\\\\")
    for k in order:
        r = s.loc[k]
        rows.append(f"{nm[k]} & {f3(r.silent)} [{f3(r.silent_lo)}, {f3(r.silent_hi)}] & {f3(r.completeness)} [{f3(r.completeness_lo)}, {f3(r.completeness_hi)}] & "
                    f"{f3(r.missing)} & {f3(r.sel_risk)} & {f3(r.accuracy)}\\\\")
    rows.append("\\midrule")
(MS / "tables/tab_confirm_summary.tex").write_text(
    "\\begin{tabular*}{\\textwidth}{@{\\extracolsep\\fill}llllll}\n\\toprule\nMethod & Silent [95\\% CI] & Completeness [95\\% CI] & Missing & Sel.\\,risk & Accuracy\\\\\n\\midrule\n"
    + "\n".join(rows[:-1]) + "\n\\botrule\n\\end{tabular*}\n")
rows = []
for ds in ("I", "S"):
    for kk, lab2 in (("vista_v2-direct", "vs.\\ direct LLM"), ("vista_v2-b8", "vs.\\ B8")):
        b = BE[(BE.scope == ds) & (BE.key == kk)].iloc[0]
        cells = []
        for cr in (3.0, 10.0):
            c = CO[(CO.scope == ds) & (CO.key == kk) & (CO.c_w_over_c_m == cr)].iloc[0]
            cells.append(f"${c['diff']:+.2f}$ [{c.lo:+.2f}, {c.hi:+.2f}]")
        hi = f"{b.hi:.2f}" if np.isfinite(b.hi) else "$\\infty$"
        rows.append(f"{ds} & {lab2} & {b.break_even:.2f} [{b.lo:.2f}, {hi}] & " + " & ".join(cells) + "\\\\")
(MS / "tables/tab_confirm_cost.tex").write_text(
    "\\begin{tabular*}{\\textwidth}{@{\\extracolsep\\fill}lllcc}\n\\toprule\n & & Break-even $c_w/c_m$ & \\multicolumn{2}{c}{Cost difference at $c_w/c_m=$}\\\\\n\\cmidrule{4-5}\n"
    "Data & Comparison & [95\\% CI] & 3 & 10\\\\\n\\midrule\n" + "\n".join(rows) + "\n\\botrule\n\\end{tabular*}\n")
rows = []
mn = {"openai/gpt-oss-120b": "gpt-oss-120b", "mistral-small:22b": "Mistral-Small-22B", "llama3.1:8b": "Llama-3.1-8B"}
for ds in ("I", "S"):
    for m in mn:
        g = PM[(PM.scope == ds) & (PM.model == m)].set_index("method")
        rows.append(f"{ds} & {mn[m]} & " + " & ".join(f"{g.loc[k, 'silent']:.3f} / {g.loc[k, 'completeness']:.3f}" for k in ("direct", "b8", "vista_v2")) + "\\\\")
(MS / "tables/tab_confirm_models.tex").write_text(
    "\\begin{tabular*}{\\textwidth}{@{\\extracolsep\\fill}llccc}\n\\toprule\nData & Proposer & Direct LLM & B8 & VISTA v2\\\\\n\\midrule\n" + "\n".join(rows) + "\n\\botrule\n\\end{tabular*}\n")

REF = json.loads((ROOT / "results/objective_reference/approved_rev2/reference_objective_179_scorer_format_rev2.json").read_text())
CLU = {k: v for k, v in json.loads((ROOT / "data/fresh/industrial/clusters.json").read_text()).items() if not k.startswith("_")}
FAM = {"I_01": "Water-pump testbed (SKAB)", "I_02": "Boiler-feed centrifugal pump (CIRA)", "I_03": "Wind turbine SCADA (Kelmarsh)",
       "I_04": "Wind-farm grid meter (Kelmarsh)", "I_05": "Fan coil unit, simulated (LBNL)", "I_06": "Substation production meter (Kelmarsh)",
       "I_07": "Offshore oil well (3W, Petrobras)", "I_08": "Three-phase flow facility (PRONTO)", "I_09": "HIL boiler process P1 (HAI 21.03)",
       "I_10": "District-heating substation (PreDist)", "I_11": "Machining centre CNC (CFAA, UPV/EHU)", "I_12": "Solar process-heat plant (Soliterm)"}
rows = []; t2s = t3s = 0
for pid in sorted(REF):
    v = REF[pid]; t2 = sum(g["status"] != "indeterminate" for g in v.values()); t3 = len(v) - t2; t2s += t2; t3s += t3
    rows.append(f"{pid.replace('_', '\\_')} & {FAM[pid]} & {CLU.get(pid, pid).replace('_', '\\_').capitalize() if CLU.get(pid) else pid.replace('_', '\\_')} & {len(v)} & {t2} & {t3}\\\\")
rows.append(f"\\midrule\nTotal & 10 independent clusters & & {t2s + t3s} & {t2s} & {t3s}\\\\")
assert (t2s, t3s) == (115, 64)
(MS / "tables/tab_confirm_data.tex").write_text("\\begin{tabular*}{\\textwidth}{@{\\extracolsep\\fill}lllrrr}\n\\toprule\nPair & Family (provider) & Cluster & Targets & Tier 2 & Tier 3\\\\\n\\midrule\n" + "\n".join(rows) + "\n\\botrule\n\\end{tabular*}\n")

# ---------------------------------------------------------------- figures (validated palette of generate_figures.py)
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.titlesize": 8.5, "axes.labelsize": 8, "xtick.labelsize": 7, "ytick.labelsize": 7,
                     "legend.fontsize": 7, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2, "axes.grid": True,
                     "grid.color": GRID, "grid.linewidth": 0.5, "axes.axisbelow": True, "axes.spines.top": False, "axes.spines.right": False,
                     "pdf.fonttype": 42, "savefig.dpi": 300})
COL = {"direct": "#f47230", "b8minus": "#00b894", "b8": "#6a4ce2", "vista_v2": "#257de0"}
MK = {"direct": "s", "b8minus": "^", "b8": "D", "vista_v2": "o"}
LB = {"direct": "Direct LLM", "b8minus": "B8$^-$ (no repair)", "b8": "B8 (two-valued + repair)", "vista_v2": "VISTA v2"}


def save(fig, name):
    FIG.mkdir(parents=True, exist_ok=True)
    for ext in ("pdf", "png"):
        fig.savefig(FIG / f"{name}.{ext}", bbox_inches="tight", dpi=300 if ext == "pdf" else 200)
    shutil.copy(FIG / f"{name}.pdf", MS / "figures" / f"{name}.pdf"); plt.close(fig)


# Fig 9: silent error rate vs completeness (the trade-off), both datasets, 95% cluster-bootstrap CIs
fig, axs = plt.subplots(1, 2, figsize=(6.9, 2.7), sharey=False)
for ax, (ds, t) in zip(axs, (("I", "Dataset I: industrial\n115 decisions $\\times$ 3 models, 10 clusters"), ("S", "Dataset S: synthetic\n130 decisions $\\times$ 3 models, 12 clusters"))):
    s = S[S.scope == ds].set_index("key")
    for k in ("direct", "b8minus", "b8", "vista_v2"):
        r = s.loc[k]
        ax.errorbar(r.completeness, r.silent, xerr=[[r.completeness - r.completeness_lo], [r.completeness_hi - r.completeness]],
                    yerr=[[r.silent - r.silent_lo], [r.silent_hi - r.silent]], fmt=MK[k], ms=6, color=COL[k], ecolor=COL[k], elinewidth=1.0, capsize=0,
                    mec="white", mew=1.0, label=LB[k], zorder=3)
        ax.annotate(LB[k].split(" (")[0], (r.completeness, r.silent), xytext={"direct": (6, 4), "b8": (6, 4), "b8minus": (-8, 4), "vista_v2": (-8, 3)}[k], textcoords="offset points", fontsize=6.5, color=INK, ha="left" if k in ("direct", "b8") else "right")
    ax.set_title(t, loc="left", color=INK); ax.set_xlabel("Completeness (correct values / values required)  $\\rightarrow$ better")
    ax.set_ylabel("Silent error rate  $\\downarrow$ better"); ax.set_ylim(bottom=0); ax.set_xlim(0.4, 0.85)
axs[1].legend(loc="upper left", frameon=False)
fig.tight_layout(); save(fig, "fig9_confirm_tradeoff")

# Fig 10: per-cluster wrong values, Dataset I (paired by cluster)
d = pc[pc.scope == "I"].copy(); d["tot"] = d.direct; d = d.sort_values("tot")
fig, ax = plt.subplots(figsize=(6.9, 2.6))
y = np.arange(len(d))
for k, off in (("direct", 0.22), ("b8", 0.0), ("vista_v2", -0.22)):
    ax.scatter(d[k], y + off, marker=MK[k], s=26, color=COL[k], edgecolor="white", linewidth=0.8, label=LB[k], zorder=3)
nn = PC[(PC.scope == "I") & (PC.method == "vista_v2")].set_index("cluster").n
ax.set_yticks(y); ax.set_yticklabels([f"{'Kelmarsh (I_03, I_04, I_06)' if c == 'KELMARSH' else c} (n={int(nn[c])})" for c in d.cluster]); ax.set_xlabel("Wrong values written (count over 3 models)")
ax.set_title("Dataset I, per independent cluster (n = decisions over 3 models)", loc="left", color=INK)
ax.legend(loc="lower right", frameon=False); fig.tight_layout(); save(fig, "fig10_confirm_clusters")

# Fig 11: expected cost difference VISTA v2 minus comparator vs c_w/c_m
fig, axs = plt.subplots(1, 2, figsize=(6.9, 2.5), sharey=True)
for ax, ds in zip(axs, ("I", "S")):
    for kk, k in (("vista_v2-direct", "direct"), ("vista_v2-b8", "b8")):
        c = CO[(CO.scope == ds) & (CO.key == kk)].sort_values("c_w_over_c_m")
        ax.fill_between(c.c_w_over_c_m, c.lo, c.hi, color=COL[k], alpha=0.15, lw=0)
        ax.plot(c.c_w_over_c_m, c["diff"], marker=MK[k], ms=4, lw=2, color=COL[k], label=f"VISTA v2 $-$ {LB[k].split(' (')[0]}")
    ax.axhline(0, color=INK2, lw=0.8); ax.set_xscale("log"); ax.set_xticks([0.5, 1, 2, 3, 5, 10]); ax.set_xticklabels(["0.5", "1", "2", "3", "5", "10"])
    ax.set_title(f"Dataset {ds}", loc="left", color=INK); ax.set_xlabel("Cost ratio $c_w/c_m$ (wrong value : missing value)")
axs[0].set_ylabel("Cost difference per decision\n(< 0: VISTA v2 cheaper)"); axs[0].legend(frameon=False, loc="lower left")
fig.tight_layout(); save(fig, "fig11_confirm_cost")
print(len(N), "macros; material:", N["FWMaterial"]); print({k: N[k] for k in ("FIBeightNonzero", "FIBeightFavV", "FIBeightFavB", "FIPminBeight", "FHtwoIPHolm")})
