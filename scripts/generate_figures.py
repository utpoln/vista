"""Generate all quantitative figures from result files (vector PDF + PNG preview).

Inputs : experiments/processed_outputs/test_decisions.csv, results/statistics/*.csv,
         experiments/logs/full_manifest.jsonl, data/metadata/decision_inventory.csv
Outputs: results/figures/fig*.pdf|png  (copied to manuscript/figures/ by the build)
Palette: validated categorical order (dataviz reference palette, light mode):
         VISTA blue #257de0, direct LLM orange #f47230, self-verification aqua #00b894,
         two-valued validator violet #6a4ce2; markers differ per method (secondary encoding).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))
from summarize import load  # noqa: E402

FIG = ROOT / "results/figures"
DEC = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "experiments/processed_outputs/test_decisions.csv"
STAT = ROOT / "results/statistics"
C = {"llm+vista": "#257de0", "llm": "#f47230", "llm_verify": "#00b894", "llm+b5": "#6a4ce2", "llm+vista_closedworld": "#008a17",
     "llm+tv_pass": "#008a17"}
MK = {"llm+vista": "o", "llm": "s", "llm_verify": "^", "llm+b5": "D", "llm+vista_closedworld": "P", "llm+tv_pass": "P"}
LBL = {"llm": "Direct LLM (B3)", "llm_verify": "LLM self-verification (B4)", "llm+b5": "Datatype/dimension gate (B5)",
       "llm+vista": "VISTA (B7)", "llm+vista_norepair": "VISTA w/o repair (B6)",
       "llm+vista_closedworld": "Full two-valued (B8)", "llm+tv_pass": "Full two-valued (B8)"}
POSTHOC = ROOT / "experiments/processed_outputs/posthoc_pint.csv"
SCOPES = [("B", "B: industrial (54 decisions/model)"), ("C", "C: synthetic (312 decisions/model)")]
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.titlesize": 8.5, "axes.labelsize": 8,
                     "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 7, "axes.edgecolor": INK2,
                     "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2, "axes.grid": True,
                     "grid.color": GRID, "grid.linewidth": 0.5, "axes.axisbelow": True, "axes.spines.top": False,
                     "axes.spines.right": False, "pdf.fonttype": 42, "savefig.dpi": 300})
W1, W2 = 3.35, 6.9  # Springer single / double column widths (inches)


def short(m):
    return {"openai/gpt-oss-120b": "gpt-oss-120b", "qwen/qwen3.5-122b": "Qwen3.5-122B", "Nemotron-3-Super-120b": "Nemotron-3-120B",
            "command-a:111b": "Command-A-111B", "llama3.3:70b": "Llama-3.3-70B", "google/gemma-4-31b": "Gemma-4-31B",
            "mistral-small:22b": "Mistral-Small-22B", "llama3.1:8b": "Llama-3.1-8B"}.get(m, m)


def save(fig, name):
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / f"{name}.pdf", bbox_inches="tight")
    fig.savefig(FIG / f"{name}.png", bbox_inches="tight", dpi=200)
    plt.close(fig)


def model_order(df):
    s = df[(df.method == "llm") & df.dataset.isin(["B", "C"])].groupby("model").correct.mean().sort_values(ascending=False)
    return list(s.index)


# ---------------------------------------------------------------------------------- fig 3
def fig_composition():
    inv = pd.read_csv(ROOT / "data/metadata/decision_inventory.csv")
    t = inv[inv.split == "test"]
    fig, axes = plt.subplots(1, 3, figsize=(W2, 2.3), gridspec_kw={"width_ratios": [1.0, 1.25, 2.1]})
    a = t[t.dataset == "A"].groupby("family").size().sort_values()
    axes[0].barh(a.index, a.values, color="#257de0", height=0.6)
    axes[0].set_title("A: Valentine (126 decisions)", loc="left"); axes[0].set_xlabel("decisions")
    b = t[t.dataset == "B"]
    piv = b.groupby(["family", "status"]).size().unstack(fill_value=0).reindex(columns=["documented", "inferred", "ambiguous"], fill_value=0)
    left = np.zeros(len(piv)); cols = {"documented": "#257de0", "inferred": "#00b894", "ambiguous": "#f2a600"}
    for st in piv.columns:
        axes[1].barh(piv.index, piv[st], left=left, color=cols[st], height=0.6, label=st, edgecolor="white", linewidth=1)
        left += piv[st].values
    axes[1].set_title("B: industrial, held-out (54)", loc="left"); axes[1].set_xlabel("decisions")
    axes[1].legend(frameon=False, loc="lower right")
    c = t[t.dataset == "C"].groupby("tag").size().sort_values()
    axes[2].barh([x.replace("_", " ") for x in c.index], c.values, color="#257de0", height=0.6)
    axes[2].set_title("C: synthetic stress tests, held-out (312)", loc="left"); axes[2].set_xlabel("decisions")
    for ax in axes:
        ax.grid(axis="y", visible=False)
    fig.tight_layout(); save(fig, "fig3_dataset_composition")


# ---------------------------------------------------------------------------------- fig 4
def fig_overall(df):
    """Silent error rate per model, industrial and synthetic panels, pair-cluster bootstrap 95% CIs."""
    ci = pd.read_csv(STAT / "method_metric_ci.csv")
    models = model_order(df)
    meths = ["llm", "llm_verify", "llm+b5", "llm+vista_closedworld", "llm+vista"]
    fig, axes = plt.subplots(1, 2, figsize=(W2, 3.0), sharey=True)
    for ax, (sc, title) in zip(axes, SCOPES):
        c = ci[(ci.scope == sc) & (ci.metric == "silent_err_rate")]
        for k, m in enumerate(meths):
            y = np.arange(len(models)) + (k - 2) * 0.15
            r = c[c.method == m].set_index("model").reindex(models)
            ax.errorbar(r.est, y, xerr=[(r.est - r.ci_lo).clip(lower=0), (r.ci_hi - r.est).clip(lower=0)], fmt=MK[m], ms=4.2,
                        color=C[m], ecolor=C[m], elinewidth=0.9, capsize=0, label=LBL[m], mec="white", mew=0.5)
        ax.set_title(title, loc="left"); ax.set_xlim(-0.02, 0.8)
        ax.set_xlabel("silent error rate (wrong value written / decisions)")
        ax.set_yticks(np.arange(len(models))); ax.set_yticklabels([short(m) for m in models]); ax.invert_yaxis()
        ax.grid(axis="y", visible=False)
    h, l = axes[0].get_legend_handles_labels()
    fig.tight_layout(rect=(0, 0.09, 1, 1))
    fig.legend(h, l, frameon=False, ncol=5, loc="lower center", bbox_to_anchor=(0.5, 0.0), fontsize=6.6, handletextpad=0.3, columnspacing=1.0)
    save(fig, "fig4_overall")


# ---------------------------------------------------------------------------------- fig 5
def fig_categories(df):
    d = df[df.dataset.isin(["B", "C"]) & df.method.isin(["llm", "llm_verify", "llm+vista"])].copy()
    d["cat"] = d.tags.fillna("-").str.split(";").str[0]
    d.loc[d.dataset == "B", "cat"] = d.loc[d.dataset == "B", "cat"].replace({"identifier_semantics": "identifier", "dimension": "dimension_trap"})
    g = d.groupby(["cat", "method"]).apply(lambda x: (x.emitted & ~x.correct).mean()).unstack()
    n = d[d.method == "llm"].groupby("cat").size()
    g = g[n.reindex(g.index) >= 16].sort_values("llm", ascending=False)
    mat = g[["llm", "llm_verify", "llm+vista"]].values
    fig, ax = plt.subplots(figsize=(W1 + 0.4, 3.6))
    im = ax.imshow(mat, cmap="Blues", vmin=0, vmax=max(0.6, np.nanmax(mat)), aspect="auto")
    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            v = mat[i, j]
            ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=6.5, color="white" if v > 0.35 else INK)
    ax.set_xticks(range(3)); ax.set_xticklabels(["Direct\nLLM", "Self-\nverification", "VISTA"])
    ax.set_yticks(range(len(g))); ax.set_yticklabels([f"{c.replace('_', ' ')} (n={n[c]})" for c in g.index])
    ax.grid(False)
    cb = fig.colorbar(im, ax=ax, fraction=0.05, pad=0.03); cb.set_label("silent error rate"); cb.outline.set_visible(False)
    ax.set_title("Silent errors by semantic category\n(B+C held-out, all models pooled; n = decisions per method)", loc="left")
    fig.tight_layout(); save(fig, "fig5_categories")
    g.assign(n=n.reindex(g.index)).to_csv(ROOT / "results/tables/category_silent_errors.csv")


# ---------------------------------------------------------------------------------- fig 6
def risk_coverage(d):
    """LLM confidence thresholding: write a value only if confidence >= c. x = value-writing coverage, y = silent errors."""
    N = len(d); conf = d.confidence.fillna(0).values
    out = []
    for c in np.unique(np.concatenate([[-1], conf])):
        keep = conf >= c
        out.append(((d.emitted.values & keep).sum() / N, ((d.emitted & ~d.correct).values & keep).sum() / N))
    return np.array(out)


PH_METHODS = [("llm", "Direct LLM", "s", "#f47230"), ("llm_verify", "Self-verification", "^", "#00b894"),
              ("llm+b5", "B5 gate", "D", "#6a4ce2"), ("llm+tv_pass", "Full two-valued", "P", "#008a17"),
              ("llm+vista_norepair", "VISTA w/o repair", "X", "#1757ac"), ("llm+vista", "VISTA", "o", "#257de0")]


def fig_risk_coverage(_df=None):
    d = load(str(POSTHOC)); d = d[~d.method.str.contains("#r")]
    fig, axes = plt.subplots(1, 2, figsize=(W2, 2.6), sharey=True)
    for ax, (sc, title) in zip(axes, SCOPES):
        x = d[d.pair_id.str.startswith(sc)]
        llm = x[x.method == "llm"].sort_values(["model", "pair_id", "target"])
        rc = risk_coverage(llm); o = np.argsort(rc[:, 0])
        ax.plot(rc[o, 0], rc[o, 1], color="#f47230", lw=1.2, alpha=0.8, label="Direct LLM, confidence threshold")
        for m, lab, mk, col in PH_METHODS:
            y = x[x.method == m]
            ax.scatter([y.emitted.mean()], [(y.emitted & ~y.correct).mean()], marker=mk, s=40, color=col, edgecolor="white",
                       linewidth=0.6, zorder=3, label=lab)
        ax.set_xlabel("value-writing coverage (values written / decisions)"); ax.set_xlim(0, 1.0); ax.set_ylim(-0.01, 0.37)
        ax.set_title(title, loc="left")
    axes[0].set_ylabel("silent error rate (wrong values / decisions)")
    h, l = axes[0].get_legend_handles_labels()
    fig.tight_layout(rect=(0, 0.1, 1, 1))
    fig.legend(h, l, frameon=False, ncol=4, loc="lower center", bbox_to_anchor=(0.5, 0.0), fontsize=6.6)
    save(fig, "fig6_risk_coverage")


# ---------------------------------------------------------------------------------- fig 7
def fig_repair_downstream(_df=None):
    """Fixed-denominator decomposition of all decisions: correctness vs completeness."""
    d = load(str(POSTHOC)); d = d[~d.method.str.contains("#r")]
    cats = [("correct value written", "#257de0"), ("correctly left empty", "#9dc8f7"),
            ("required value missing", "#bdbdbd"), ("wrong value written", "#ec4647")]
    meths = [m for m, *_ in PH_METHODS]
    labs = {m: l for m, l, *_ in PH_METHODS}
    fig, axes = plt.subplots(1, 2, figsize=(W2, 2.35), sharey=True)
    rows = []
    for ax, (sc, title) in zip(axes, SCOPES):
        x = d[d.pair_id.str.startswith(sc)]
        left = np.zeros(len(meths))
        vals = []
        for m in meths:
            y = x[x.method == m]
            E, Cc, G = y.emitted, y.correct, y.gold_has_match
            vals.append([(E & Cc).mean(), (~G & ~E).mean(), (G & ~E).mean(), (E & ~Cc).mean()])
            rows.append({"scope": sc, "method": m, **dict(zip([c for c, _ in cats], vals[-1]))})
        vals = np.array(vals)
        for j, (cname, col) in enumerate(cats):
            ax.barh(np.arange(len(meths)), vals[:, j], left=left, color=col, height=0.66, edgecolor="white", linewidth=1, label=cname)
            for i, v in enumerate(vals[:, j]):
                if v >= 0.07:
                    ax.text(left[i] + v / 2, i, f"{v:.2f}", ha="center", va="center", fontsize=6,
                            color="white" if col in ("#257de0", "#ec4647") else INK)
            left += vals[:, j]
        ax.set_yticks(np.arange(len(meths))); ax.set_yticklabels([labs[m] for m in meths]); ax.invert_yaxis()
        ax.set_xlim(0, 1); ax.set_xlabel("share of all decisions"); ax.set_title(title, loc="left"); ax.grid(axis="y", visible=False)
    h, l = axes[0].get_legend_handles_labels()
    fig.tight_layout(rect=(0, 0.1, 1, 1))
    fig.legend(h, l, frameon=False, ncol=4, loc="lower center", bbox_to_anchor=(0.5, 0.0), fontsize=6.6)
    save(fig, "fig7_outcomes_downstream")
    pd.DataFrame(rows).to_csv(ROOT / "results/tables/decision_decomposition.csv", index=False)


# ---------------------------------------------------------------------------------- fig 8
def fig_ablation_efficiency(df):
    d = df[df.dataset.isin(["B", "C"])]
    rows = []
    for sc in ["B", "C", "BC"]:
        x0 = d[d.dataset.isin(list(sc))]
        base = x0[x0.method == "llm+vista"]
        b_se, b_acc = (base.emitted & ~base.correct).mean(), base.correct.mean()
        for m in sorted(x0.method.unique()):
            if m.startswith("llm+vista_") and m != "llm+vista":
                x = x0[x0.method == m]
                rows.append((sc, m.replace("llm+vista_", "").replace("minus_", "− "), (x.emitted & ~x.correct).mean() - b_se, x.correct.mean() - b_acc))
    allab = pd.DataFrame(rows, columns=["scope", "variant", "d_silent", "d_acc"])
    allab.to_csv(ROOT / "results/tables/ablation_deltas_by_scope.csv", index=False)
    allab[allab.scope == "BC"].drop(columns="scope").to_csv(ROOT / "results/tables/ablation_deltas.csv", index=False)
    order = allab[allab.scope == "BC"].sort_values("d_silent").variant.tolist()
    ab = allab[allab.scope == "BC"].set_index("variant").reindex(order).reset_index()
    fig, axes = plt.subplots(1, 3, figsize=(W2, 3.0), gridspec_kw={"width_ratios": [1, 1, 1]})
    y = np.arange(len(order))
    for ax, met, ttl in [(axes[0], "d_silent", "Δ silent error rate"), (axes[1], "d_acc", "Δ accuracy")]:
        for sc, mk, fc in [("B", "o", INK), ("C", "s", "none")]:
            r = allab[allab.scope == sc].set_index("variant").reindex(order)
            ax.scatter(r[met], y, marker=mk, s=18, facecolors=fc, edgecolors=INK, linewidths=0.8,
                       label={"B": "B: industrial", "C": "C: synthetic"}[sc], zorder=3)
        ax.axvline(0, color=INK2, lw=0.8); ax.grid(axis="y", visible=False); ax.invert_yaxis()
        ax.set_title(ttl, loc="left"); ax.set_yticks(y)
    axes[1].set_yticklabels([])
    nice = {"closedworld": "closed world (UNK as SAT)", "noobligations": "no obligations", "norepair": "no repair",
            "noconvrepair": "no conversion repair", "noaltrepair": "no alternative repair"}
    axes[0].set_yticklabels([nice.get(v, v.replace("− ", "without ").replace("_", " ")) for v in ab.variant])
    mf = pd.read_csv(ROOT / "results/statistics/final_request_status.csv")
    mf = mf[(mf.repeat == 0) & (mf.status == "ok")].drop_duplicates(["pair_id", "model", "stage"])
    lat = mf.groupby(["model", "stage"]).latency_s.median().unstack()
    vr = d[d.method == "llm+vista"].groupby(["model", "pair_id"]).runtime_ms.sum().groupby("model").median() / 1000
    models = model_order(df)
    yy = np.arange(len(models))
    ax = axes[2]
    ax.scatter(lat.reindex(models)["map"], yy, marker="s", color=C["llm"], s=20, label="LLM mapping call", zorder=3)
    ax.scatter(lat.reindex(models)["verify"], yy, marker="^", color=C["llm_verify"], s=20, label="self-verification", zorder=3)
    ax.scatter(vr.reindex(models), yy, marker="o", color=C["llm+vista"], s=20, label="VISTA (all targets)", zorder=3)
    ax.set_xscale("log"); ax.set_yticks(yy); ax.set_yticklabels([short(m) for m in models], fontsize=6.3); ax.invert_yaxis()
    ax.yaxis.tick_right()
    ax.set_xlabel("median s per schema pair (log)"); ax.set_title("Computational cost", loc="left")
    ax.grid(axis="y", visible=False)
    h1, l1 = axes[0].get_legend_handles_labels(); h2, l2 = ax.get_legend_handles_labels()
    fig.tight_layout(rect=(0, 0.08, 1, 1), w_pad=0.6)
    fig.legend(h1 + h2, l1 + l2, frameon=False, ncol=5, loc="lower center", bbox_to_anchor=(0.5, 0.0), fontsize=6.5)
    save(fig, "fig8_ablation_efficiency")
    lat.assign(vista_s=vr).to_csv(ROOT / "results/tables/efficiency.csv")


if __name__ == "__main__":
    df = load(str(DEC))
    df = df[~df.method.str.contains("#r")]
    fig_composition(); fig_overall(df); fig_categories(df); fig_risk_coverage(df); fig_repair_downstream(df)
    if (ROOT / "experiments/logs/full_manifest.jsonl").exists():
        fig_ablation_efficiency(df)
    print("figures written to", FIG)
