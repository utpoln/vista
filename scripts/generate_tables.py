"""Generate LaTeX tables directly from result files (no manual transcription).
Outputs results/tables/*.tex (copied into manuscript/tables/)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))
from summarize import load, summarize  # noqa: E402

TAB = ROOT / "results/tables"
STAT = ROOT / "results/statistics"
DEC = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "experiments/processed_outputs/test_decisions.csv"
SHORT = {"openai/gpt-oss-120b": "gpt-oss-120b", "qwen/qwen3.5-122b": "Qwen3.5-122B", "Nemotron-3-Super-120b": "Nemotron-3-Super-120B",
         "command-a:111b": "Command-A-111B", "llama3.3:70b": "Llama-3.3-70B", "google/gemma-4-31b": "Gemma-4-31B",
         "mistral-small:22b": "Mistral-Small-22B", "llama3.1:8b": "Llama-3.1-8B", "-": "--", "ALL": "all models"}
MNAME = {"exact": "B1 exact name", "lexical": "B2 lexical", "embedding": "B2 embedding", "cupid": "B2 Cupid (Valentine)",
         "llm": "B3 direct LLM", "llm_verify": "B4 LLM self-verification", "llm+b5": "B5 two-valued validator",
         "llm+vista_norepair": "B6 VISTA w/o repair", "llm+vista": "B7 VISTA", "lexical+vista": "VISTA over B2 lexical",
         "embedding+vista": "VISTA over B2 embedding", "llm_verify+vista": "VISTA over B4"}


def f(x, d=3):
    return "--" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.{d}f}"


def write(name, body):
    TAB.mkdir(parents=True, exist_ok=True)
    (TAB / f"{name}.tex").write_text(body)


def t_datasets():
    inv = pd.read_csv(ROOT / "data/metadata/decision_inventory.csv")
    rows = []
    for (ds, sp), g in inv.groupby(["dataset", "split"]):
        rows.append((ds, sp, g.pair.nunique(), g.family.nunique(), len(g), int(g.match.sum()), int((~g.match).sum())))
    desc = {"A": "Valentine", "B": "industrial $\\rightarrow$ MTConnect", "C": "synthetic"}
    body = ["\\setlength{\\tabcolsep}{4pt}\\begin{tabular}{llrrrrr}", "\\toprule",
            "Dataset & Split & Pairs & Families & Decisions & Match & No match \\\\", "\\midrule"]
    for ds, sp, p, fam, n, m, nm in rows:
        body.append(f"{ds}: {desc[ds]} & {sp} & {p} & {fam} & {n} & {m} & {nm} \\\\")
    body += ["\\bottomrule", "\\end{tabular}"]
    write("tab_datasets", "\n".join(body))


def t_models():
    cfg = yaml.safe_load(open(ROOT / "configs/models.yaml"))
    man = pd.read_csv(ROOT / "results/statistics/final_request_status.csv")  # written by generate_numbers.py
    man["usage"] = man.usage.apply(lambda u: __import__("ast").literal_eval(u) if isinstance(u, str) and u.startswith("{") else None)
    body = ["\\setlength{\\tabcolsep}{4pt}\\begin{tabular}{llrrrr}", "\\toprule",
            "Model id & Family & Requests & Parsed & Latency (s) & Tokens \\\\", "\\midrule"]
    for m in cfg["models"]:
        g = man[(man.model == m["id"]) & (man.repeat == 0)]
        tok = g.usage.apply(lambda u: (u or {}).get("total_tokens") if isinstance(u, dict) else None).dropna()
        body.append(f"\\texttt{{{m['id']}}} & {m['family']} & {len(g)} & {int(g.parse_ok.fillna(False).sum())} & "
                    f"{f(g.latency_s.median(), 1)} & {int(tok.median()) if len(tok) else '--'} \\\\")
    body += ["\\bottomrule", "\\end{tabular}"]
    write("tab_models", "\n".join(body))


def t_overall(df):
    d = df[df.dataset.isin(["B", "C"])]
    s = summarize(d)
    meths = ["llm", "llm_verify", "llm+b5", "llm+vista"]
    order = d[d.method == "llm"].groupby("model").correct.mean().sort_values(ascending=False).index
    code = {"llm": "B3", "llm_verify": "B4", "llm+b5": "B5", "llm+vista": "B7"}
    body = ["\\setlength{\\tabcolsep}{4pt}\\begin{tabular}{llrrrrrr}", "\\toprule",
            "Model & Meth. & Silent & Acc. & Cov. & Sel.\\ risk & F1 & Dn.\\ err. \\\\", "\\midrule"]
    for mo in order:
        for i, me in enumerate(meths):
            r = s[(s.method == me) & (s.model == mo)].iloc[0]
            best = me == "llm+vista"
            def b(x):
                return f"\\textbf{{{x}}}" if best else x
            body.append(f"{SHORT[mo] if i == 0 else ''} & {code[me]} & {b(f(r.silent_err_rate))} & {f(r.accuracy)} & {f(r.coverage)} & "
                        f"{f(r.selective_risk)} & {f(r.F1)} & {f(r.dn_error_rate)} \\\\")
        body.append("\\addlinespace")
    body[-1] = "\\bottomrule"
    body.append("\\end{tabular}")
    write("tab_overall", "\n".join(body))


def t_by_dataset(df):
    s = []
    for ds in ["A", "B", "C"]:
        x = summarize(df[df.dataset == ds], by=("method",))
        x["dataset"] = ds
        s.append(x)
    s = pd.concat(s)
    meths = ["exact", "lexical", "embedding", "cupid", "llm", "llm_verify", "llm+b5", "llm+vista_norepair", "llm+vista",
             "embedding+vista", "llm_verify+vista"]
    body = ["\\setlength{\\tabcolsep}{3pt}\\begin{tabular}{lrrrrrrrrr}", "\\toprule",
            " & \\multicolumn{3}{c}{A: Valentine} & \\multicolumn{3}{c}{B: industrial} & \\multicolumn{3}{c}{C: synthetic} \\\\",
            "\\cmidrule(lr){2-4}\\cmidrule(lr){5-7}\\cmidrule(lr){8-10}",
            "Method & Silent & Acc. & Cov. & Silent & Acc. & Cov. & Silent & Acc. & Cov. \\\\", "\\midrule"]
    for me in meths:
        cells = []
        for ds in ["A", "B", "C"]:
            r = s[(s.method == me) & (s.dataset == ds)]
            if len(r):
                r = r.iloc[0]; cells += [f(r.silent_err_rate), f(r.accuracy), f(r.coverage)]
            else:
                cells += ["--"] * 3
        body.append(f"{MNAME[me]} & " + " & ".join(cells) + " \\\\")
        if me in ("cupid", "llm+vista"):
            body.append("\\midrule")
    body += ["\\bottomrule", "\\end{tabular}"]
    write("tab_by_dataset", "\n".join(body))
    s.to_csv(TAB / "summary_by_dataset.csv", index=False)


def t_paired():
    pc = pd.read_csv(STAT / "paired_comparisons.csv")
    po = pd.read_csv(STAT / "pooled_comparisons.csv")
    x = pd.concat([po, pc])
    x = x[(x.scope == "BC") & (x.metric.isin(["silent_err_rate", "accuracy"]))]
    comps = ["llm+vista vs llm", "llm+vista vs llm_verify", "llm+vista vs llm+b5", "llm+vista vs llm+vista_closedworld"]
    lab = {"llm+vista vs llm": "B7 vs B3", "llm+vista vs llm_verify": "B7 vs B4",
           "llm+vista vs llm+b5": "B7 vs B5", "llm+vista vs llm+vista_closedworld": "B7 vs closed world"}
    body = ["\\setlength{\\tabcolsep}{4pt}\\begin{tabular}{lrrrr}", "\\toprule",
            "Model & $\\Delta$ silent [95\\% CI] & $p$ & $\\Delta$ accuracy [95\\% CI] & $p$ \\\\", "\\midrule"]
    for c in comps:
        body.append(f"\\multicolumn{{5}}{{l}}{{\\textit{{{lab[c]}}}}} \\\\")
        mods = ["ALL"] + (sorted(pc.model.unique(), key=lambda m: SHORT.get(m, m)) if c == "llm+vista vs llm" else [])
        for mo in mods:
            se = x[(x.comparison == c) & (x.model == mo) & (x.metric == "silent_err_rate")]
            ac = x[(x.comparison == c) & (x.model == mo) & (x.metric == "accuracy")]
            if not len(se):
                continue
            se, ac = se.iloc[0], ac.iloc[0]
            pf = lambda v: "$<$0.001" if v < 0.001 else f(v, 3)
            ps = pf(se.p_perm if mo == "ALL" else se.p_holm)
            pa = pf(ac.p_perm if mo == "ALL" else ac.p_holm)
            body.append(f"{SHORT.get(mo, mo)} & {f(se['diff'])} [{f(se.ci_lo)},\\,{f(se.ci_hi)}] & {ps} & "
                        f"{f(ac['diff'])} [{f(ac.ci_lo)},\\,{f(ac.ci_hi)}] & {pa} \\\\")
        body.append("\\midrule")
    body[-1] = "\\bottomrule"
    body.append("\\end{tabular}")
    write("tab_paired", "\n".join(body))


def t_ablation():
    ab = pd.read_csv(TAB / "ablation_deltas.csv")
    nice = {"closedworld": "closed world (UNK $\\Rightarrow$ SAT)", "noobligations": "no evidence obligations",
            "norepair": "no repair", "noconvrepair": "no conversion repair", "noaltrepair": "no alternative repair"}
    body = ["\\begin{tabular}{lrr}", "\\toprule", "Variant (vs full VISTA) & $\\Delta$ silent error rate & $\\Delta$ accuracy \\\\", "\\midrule"]
    for _, r in ab.iterrows():
        v = r.variant
        name = nice.get(v, v.replace("− ", "without ").replace("_", " "))
        body.append(f"{name} & {r.d_silent:+.3f} & {r.d_acc:+.3f} \\\\")
    body += ["\\bottomrule", "\\end{tabular}"]
    write("tab_ablation", "\n".join(body))


def t_ladder():
    """Baseline ladder (post-hoc tier T2): same constraints/profiles/repair, differing only in UNK handling and obligations."""
    cov = pd.read_csv(ROOT / "results/posthoc/coverage_completeness.csv").set_index(["scope", "method"])
    rows = [("llm", "B3"), ("llm_verify", "B4"), ("llm+b5", "B5"), ("llm+tv_pass_norepair", "B8$^-$"), ("llm+tv_pass", "B8"),
            ("llm+tv_fail", "B9"), ("llm+vista_noobligations", "B7$^{\\circ}$"), ("llm+vista_norepair", "B6"), ("llm+vista", "B7 VISTA")]
    g = lambda x: f"{x:.3f}"[1:] if x < 1 else f"{x:.2f}"
    body = [r"\setlength{\tabcolsep}{2.5pt}", r"\begin{tabular}{lcccc@{\hspace{6pt}}cccc}", r"\toprule",
            r" & \multicolumn{4}{c}{B: industrial} & \multicolumn{4}{c}{C: synthetic}\\",
            r"\cmidrule(lr){2-5}\cmidrule(lr){6-9}",
            r"Method & Silent [95\% CI] & Acc. & V.cov. & Compl. & Silent [95\% CI] & Acc. & V.cov. & Compl.\\", r"\midrule"]
    for m, lab in rows:
        cells = []
        for sc in ["B", "C"]:
            r = cov.loc[(sc, m)]
            cells += [f"{g(r.m_wrong_write)} [{g(r.m_wrong_write_lo)}, {g(r.m_wrong_write_hi)}]", g(r.m_correct), g(r.m_value_cov),
                      g(r.completeness_values)]
        body.append(lab + " & " + " & ".join(cells) + r" \\")
        if m in ("llm+b5", "llm+tv_fail"):
            body.append(r"\addlinespace[2pt]")
    body += [r"\bottomrule", r"\end{tabular}"]
    write("tab_ladder", "\n".join(body))


if __name__ == "__main__":
    df = load(str(DEC)); df = df[~df.method.str.contains("#r")]
    t_datasets(); t_overall(df); t_by_dataset(df)
    for fn in (t_models, t_paired, t_ablation, t_ladder):
        try:
            fn()
        except FileNotFoundError as e:
            print("skip", fn.__name__, e)
    print("tables written to", TAB)
