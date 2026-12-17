"""Write manuscript/numbers.tex: every number quoted in the manuscript text as a LaTeX macro,
computed from result files (no manual transcription). Also writes results/numbers.json for audits."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))
from summarize import load, summarize  # noqa: E402

DEC = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "experiments/processed_outputs/test_decisions.csv"
STAT = ROOT / "results/statistics"
N = {}
META = {}  # macro -> (evidence tier, source files); see research/EVIDENCE_TIERS.md
TIER, SRC = "T1", "experiments/processed_outputs/test_decisions.csv, results/statistics/*.csv"


def put(name, val, fmt="{:.3f}"):
    META[name] = (TIER, SRC)
    N[name] = val if isinstance(val, str) else (fmt.format(val) if val is not None and not (isinstance(val, float) and np.isnan(val)) else "--")


def pct(x):
    return f"{100 * x:.1f}\\%"


df = load(str(DEC)); df = df[~df.method.str.contains("#r")]
bc = df[df.dataset.isin(["B", "C"])]
S = summarize(bc, by=("method",)).set_index("method")
SM = summarize(bc).set_index(["method", "model"])
models = sorted(bc.model[bc.method == "llm"].unique())
put("NModels", len(models), "{:d}")
put("NDecBC", int((bc.method == "llm").sum() / len(models)), "{:d}")
put("NDecTotal", int(df[(df.method == "llm")].groupby("model").size().iloc[0]), "{:d}")
for key, m in [("LLM", "llm"), ("Verify", "llm_verify"), ("BFive", "llm+b5"), ("Vista", "llm+vista"), ("NoRep", "llm+vista_norepair"),
               ("Closed", "llm+vista_closedworld"), ("VerVista", "llm_verify+vista"), ("NoObl", "llm+vista_noobligations")]:
    if m in S.index:
        r = S.loc[m]
        put(f"Silent{key}", r.silent_err_rate); put(f"Acc{key}", r.accuracy); put(f"Cov{key}", r.coverage)
        put(f"Risk{key}", r.selective_risk); put(f"Dn{key}", r.get("dn_error_rate", np.nan)); put(f"Fone{key}", r.F1)
        put(f"SilentPct{key}", pct(r.silent_err_rate)); put(f"DnPct{key}", pct(r.get("dn_error_rate", np.nan)))
        put(f"SilentN{key}", int(r.silent_errors), "{:d}"); put(f"N{key}", int(r.N), "{:d}")
put("SilentRedPct", pct(1 - S.loc["llm+vista"].silent_err_rate / S.loc["llm"].silent_err_rate))
put("DnRedPct", pct(1 - S.loc["llm+vista"].dn_error_rate / S.loc["llm"].dn_error_rate))
# per-model ranges
sl = SM.xs("llm", level=0).silent_err_rate; sv = SM.xs("llm+vista", level=0).silent_err_rate
al = SM.xs("llm", level=0).accuracy; av = SM.xs("llm+vista", level=0).accuracy; cv = SM.xs("llm+vista", level=0).coverage
put("SilentLLMMin", sl.min()); put("SilentLLMMax", sl.max()); put("SilentVistaMin", sv.min()); put("SilentVistaMax", sv.max())
put("AccLLMMin", al.min()); put("AccLLMMax", al.max()); put("AccVistaMin", av.min()); put("AccVistaMax", av.max())
put("CovVistaMin", cv.min()); put("CovVistaMax", cv.max())
put("NModelsAccUp", int(((av - al) > 0).sum()), "{:d}")
# pooled paired comparisons
po = pd.read_csv(STAT / "pooled_comparisons.csv"); pc = pd.read_csv(STAT / "paired_comparisons.csv")
for key, comp in [("LLM", "llm+vista vs llm"), ("Verify", "llm+vista vs llm_verify"), ("BFive", "llm+vista vs llm+b5"),
                  ("Closed", "llm+vista vs llm+vista_closedworld"), ("NoRep", "llm+vista vs llm+vista_norepair"), ("VerLLM", "llm_verify vs llm")]:
    for met, mk in [("silent_err_rate", "Silent"), ("accuracy", "Acc"), ("coverage", "Cov")]:
        r = po[(po.scope == "BC") & (po.comparison == comp) & (po.metric == met)]
        if len(r):
            r = r.iloc[0]
            put(f"D{mk}{key}", r["diff"], "{:+.3f}"); put(f"D{mk}{key}Lo", r.ci_lo, "{:+.3f}"); put(f"D{mk}{key}Hi", r.ci_hi, "{:+.3f}")
            put(f"P{mk}{key}", r.p_perm, "{:.4f}")
        g = pc[(pc.scope == "BC") & (pc.comparison == comp) & (pc.metric == met)]
        if len(g):
            put(f"NSig{mk}{key}", int((g.p_holm < 0.05).sum()), "{:d}")
            put(f"MaxPHolm{mk}{key}", g.p_holm.max(), "{:.4f}")
# per dataset
for ds in ["A", "B", "C"]:
    s = summarize(df[df.dataset == ds], by=("method",)).set_index("method")
    for key, m in [("LLM", "llm"), ("Vista", "llm+vista"), ("Verify", "llm_verify"), ("BFive", "llm+b5"), ("Cupid", "cupid"),
                   ("Emb", "embedding"), ("Lex", "lexical"), ("EmbVista", "embedding+vista"), ("Exact", "exact")]:
        if m in s.index:
            put(f"Acc{key}{ds}", s.loc[m].accuracy); put(f"Silent{key}{ds}", s.loc[m].silent_err_rate); put(f"Cov{key}{ds}", s.loc[m].coverage)
            put(f"CorrFone{key}{ds}", s.loc[m].corr_F1)
    if "dn_error_rate" in s and ds != "A":
        for key, m in [("LLM", "llm"), ("Vista", "llm+vista")]:
            put(f"Dn{key}{ds}", s.loc[m].dn_error_rate)
# Dataset B evidence-supported subset
bb = df[(df.dataset == "B") & df.gold_status.isin(["documented", "inferred"])]
s = summarize(bb, by=("method",)).set_index("method")
put("NDecBdocinf", int(len(bb[bb.method == "llm"]) / len(models)), "{:d}")
for key, m in [("LLM", "llm"), ("Vista", "llm+vista")]:
    put(f"Silent{key}Bdocinf", s.loc[m].silent_err_rate); put(f"Acc{key}Bdocinf", s.loc[m].accuracy)
# outcomes / repairs of VISTA on B+C
v = bc[bc.method == "llm+vista"]
oc = v.outcome.value_counts(normalize=True)
for o, k in [("ACCEPT", "Accept"), ("ACCEPT_REPAIRED", "Repaired"), ("REJECT", "Reject"), ("ABSTAIN", "Abstain"), ("NO_MATCH", "NoMatch")]:
    put(f"Frac{k}", pct(oc.get(o, 0.0)))
rep = v[v.outcome == "ACCEPT_REPAIRED"]
put("NRepaired", len(rep), "{:d}"); put("NRepairedCorrect", int(rep.correct.sum()), "{:d}")
put("RepairPrecPct", pct(rep.correct.mean() if len(rep) else np.nan))
put("NRepConv", int((rep.repair == "conversion").sum()), "{:d}"); put("NRepAlt", int((rep.repair == "alternative").sum()), "{:d}")
ab = v[v.outcome == "ABSTAIN"]
put("NAbstain", len(ab), "{:d}")
llm = bc[bc.method == "llm"].set_index(["model", "pair_id", "target"])
abk = ab.set_index(["model", "pair_id", "target"]).index
put("AbstainLLMWrongPct", pct((~llm.loc[abk].correct).mean() if len(abk) else np.nan))
ab_tags = ab.tags.fillna("-").str.split(";").str[0].value_counts(normalize=True)
put("AbstainMissingMetaPct", pct(ab_tags.get("missing_metadata", 0.0)))
# silent errors remaining under VISTA: categories
rem = v[v.emitted & ~v.correct]
put("NSilentVista", len(rem), "{:d}")
(ROOT / "results/tables").mkdir(parents=True, exist_ok=True)
rem[["pair_id", "model", "target", "final_source", "final_transform", "gold_sources", "tags", "repair", "statuses"]].to_csv(
    ROOT / "results/tables/vista_residual_silent_errors.csv", index=False)

# residual silent errors of VISTA: breakdown
gs = rem.gold_sources.fillna("")
in_gold = [isinstance(sv, str) and sv in g.split(";") for sv, g in zip(rem.final_source, gs)]
in_gold = pd.Series(in_gold, index=rem.index)
none = rem.gold_sources.isna()
put("NResNoGold", int(none.sum()), "{:d}"); put("NResWrongSrc", int((~in_gold & ~none).sum()), "{:d}")
put("NResWrongTr", int(in_gold.sum()), "{:d}")
put("NResWrongTrRepair", int((in_gold & (rem.repair == "conversion")).sum()), "{:d}")
put("ResCorrPct", pct(1 - in_gold.mean()))
put("NRepairedWrong", len(rep) - int(rep.correct.sum()), "{:d}")

# confidence-threshold baseline at VISTA's coverage
l_ = bc[bc.method == "llm"]; conf = l_.confidence.fillna(0).values; Nl = len(l_)
rc_ = np.array([(float((conf >= c).mean()), float(((l_.emitted & ~l_.correct).values & (conf >= c)).sum() / Nl)) for c in np.unique(conf)])
cov_v = float(v.committed.mean()); i_ = int(np.argmin(abs(rc_[:, 0] - cov_v)))
put("ThrSilentAtVistaCov", rc_[i_, 1]); put("ThrCovAtVistaCov", rc_[i_, 0])
put("ThrRatio", rc_[i_, 1] / S.loc["llm+vista"].silent_err_rate, "{:.1f}")
j_ = int(np.argmin(rc_[:, 0])); put("ThrMinCov", pct(rc_[j_, 0])); put("ThrSilentAtMinCov", rc_[j_, 1])
eff = pd.read_csv(ROOT / "results/tables/efficiency.csv")
r_ = eff["map"] / eff.vista_s
put("CostRatioMin", f"{int(round(r_.min(), -3)):,}".replace(",", "\\,")); put("CostRatioMax", f"{int(round(r_.max(), -3)):,}".replace(",", "\\,"))
put("VistaMsMax", eff.vista_s.max() * 1000, "{:.1f}")
# inference failures
man = pd.concat([pd.DataFrame([json.loads(l) for l in open(ROOT / f"experiments/logs/{f}")])
                 for f in ["full_manifest.jsonl", "full_stream_retry_manifest.jsonl"]])
man = man[man.repeat == 0].drop_duplicates(["pair_id", "model", "stage"], keep="last")  # retry overrides
man.to_csv(ROOT / "results/statistics/final_request_status.csv", index=False)
put("NEmptyVerifyQwen", int(((man.model == "qwen/qwen3.5-122b") & (man.stage == "verify") & (man.status == "empty")).sum()), "{:d}")
put("NUnparsedMapLlama", int(((man.model == "llama3.3:70b") & (man.stage == "map") & ~man.parse_ok.fillna(False).astype(bool)).sum()), "{:d}")
for st in ["map", "verify"]:
    g = man[man.stage == st]
    put(f"NReq{st.capitalize()}", len(g), "{:d}")
    put(f"NFail{st.capitalize()}", int(((g.status != "ok") | (~g.parse_ok.fillna(False).astype(bool))).sum()), "{:d}")

# Dataset A with the FROZEN code (pre-registered no-harm check), see DECISION_LOG D12
fz = ROOT / "experiments/processed_outputs/test_decisions_frozen_code.csv"
TIER, SRC = "T0", "experiments/processed_outputs/test_decisions_frozen_code.csv (frozen code)"
if fz.exists():
    f = load(str(fz)); f = f[(f.dataset == "A") & ~f.method.str.contains("#r")]
    s = summarize(f, by=("method",)).set_index("method")
    for key, m in [("LLM", "llm"), ("Vista", "llm+vista")]:
        put(f"AccFrozen{key}A", s.loc[m].accuracy); put(f"CovFrozen{key}A", s.loc[m].coverage)
    put("NAbstainFrozenA", int((f[f.method == "llm+vista"].outcome == "ABSTAIN").sum()), "{:d}")
    put("NDecAAll", int((f.method == "llm+vista").sum()), "{:d}")
TIER, SRC = "T1", "experiments/processed_outputs/test_decisions.csv, results/statistics/*.csv"
# Dataset A residual-harm diagnosis (fixed code)
a = df[(df.dataset == "A") & (df.method == "llm+vista")].set_index(["model", "pair_id", "target"])
la = df[(df.dataset == "A") & (df.method == "llm")].set_index(["model", "pair_id", "target"]).correct
a = a.assign(llm_correct=la)
lost = a[a.llm_correct & ~a.correct]
put("NLostA", len(lost), "{:d}")
put("NLostAbstainA", int((lost.outcome == "ABSTAIN").sum()), "{:d}")
put("NLostRejectA", int((lost.outcome == "REJECT").sum()), "{:d}")
# repeatability
rp = ROOT / "results/statistics/repeatability.csv"
if rp.exists():
    r = pd.read_csv(rp)
    put("RepAgreeMin", pct(r.output_agreement.min())); put("RepAgreeMax", pct(r.output_agreement.max()))
    v_ = r[r.base == "llm+vista"]; l_ = r[r.base == "llm"]
    put("RepSilentVistaMin", v_.silent_min.min()); put("RepSilentVistaMax", v_.silent_max.max())
    put("RepSilentLLMMin", l_.silent_min.min()); put("RepSilentLLMMax", l_.silent_max.max())
# sensitivity without Command-A
sw = summarize(bc[bc.model != "command-a:111b"], by=("method",)).set_index("method")
put("SilentLLMnoCA", sw.loc["llm"].silent_err_rate); put("SilentVistanoCA", sw.loc["llm+vista"].silent_err_rate)
# transport retries and model-side failures
orig = pd.DataFrame([json.loads(l) for l in open(ROOT / "experiments/logs/full_manifest.jsonl")])
orig = orig[orig.repeat == 0].drop_duplicates(["pair_id", "model", "stage"], keep="last")
put("NStreamRetried", int(orig.status.isin(["http_error", "timeout"]).sum()), "{:d}")
# ---------------- correction round (tier T2 post-hoc; T3 fresh) ----------------
TIER, SRC = "T2", "results/posthoc/*.csv <- experiments/processed_outputs/posthoc_*.csv"
PH = ROOT / "results/posthoc"
if (PH / "coverage_completeness.csv").exists():
    cov = pd.read_csv(PH / "coverage_completeness.csv").set_index(["scope", "method"])
    keys = {"llm": "LLM", "llm_verify": "Verify", "llm+b5": "BFive", "llm+tv_pass": "TwoV", "llm+tv_fail": "TwoVFail",
            "llm+tv_pass_norepair": "TwoVNoRep", "llm+vista_norepair": "NoRep", "llm+vista": "Vista", "llm+vista_gate": "Gate",
            "llm+vista_noobligations": "NoObl"}
    sk = {"B": "B", "C": "C", "BC": "BC"}
    for (sc, m), r in cov.iterrows():
        if m not in keys:
            continue
        k = keys[m] + sk[sc]
        put(f"ValCov{k}", pct(r.m_value_cov)); put(f"DecCov{k}", pct(r.m_decision_cov))
        put(f"Compl{k}", pct(r.completeness_values)); put(f"Missing{k}", r.m_missing_required)
        put(f"Silent{k}", r.m_wrong_write); put(f"Acc{k}", r.m_correct)
        put(f"SilentLo{k}", r.m_wrong_write_lo); put(f"SilentHi{k}", r.m_wrong_write_hi)
        put(f"Abst{k}", pct(r.m_abstain)); put(f"Rej{k}", pct(r.m_reject)); put(f"NoMatch{k}", pct(r.m_nomatch))
        put(f"CorrWithheld{k}", pct(r.m_correct_withheld)); put(f"CorrWrite{k}", pct(r.m_correct_write))
        put(f"CellCompl{k}", pct(r.cells_completeness)); put(f"CellWrongExp{k}", pct(r.cells_wrong_per_expected))
        put(f"CellWrongEm{k}", pct(r.cells_wrong_per_emitted)); put(f"CellMissExp{k}", pct(r.cells_missing_per_expected))
    inc = pd.read_csv(PH / "increments.csv")
    ik = {"B5 -> full two-valued (unknown=pass, no repair): extra constraints": "Constr", "full two-valued: + repair": "Repair",
          "full two-valued -> VISTA: three-valued + obligations": "Three", "no-repair: two-valued -> three-valued+obligations": "ThreeNoRep",
          "three-valued without obligations -> with obligations": "Obl", "LLM -> VISTA (total)": "Total", "unknown=fail -> VISTA": "Fail"}
    for _, r in inc.iterrows():
        k = ik[r.step] + r.scope
        for met, mk in [("silent", "Sil"), ("accuracy", "Acc"), ("value_cov", "Cov"), ("missing_required", "Miss")]:
            put(f"Inc{mk}{k}", r[met]); put(f"Inc{mk}Lo{k}", r[met + "_lo"]); put(f"Inc{mk}Hi{k}", r[met + "_hi"])
    cs = pd.read_csv(PH / "cost_sensitive.csv")
    for (sc, base, m), g in cs.groupby(["scope", "base", "method"]):
        if (base, m) in [("llm", "llm+vista"), ("llm+tv_pass", "llm+vista"), ("llm", "llm+tv_pass")]:
            tag = {"llm+vista": "Vista", "llm+tv_pass": "TwoV"}[m] + ("VsLLM" if base == "llm" else "VsTwoV") + sc
            put(f"BreakEven{tag}", g.break_even_ratio.iloc[0], "{:.1f}")
            for _, r in g.iterrows():
                rr = {0.5: "Half", 1: "One", 2: "Two", 3: "Three", 5: "Five", 10: "Ten"}[r.ratio_wrong_to_missing]
                put(f"Cost{rr}{tag}", r.diff_vs_base); put(f"CostLo{rr}{tag}", r.diff_lo); put(f"CostHi{rr}{tag}", r.diff_hi)
    us = pd.read_csv(PH / "unit_sensitivity.csv").set_index(["unit_semantics", "scope", "method"])
    for tag, us_ in [("Pint", "pint (frozen)"), ("Rot", "rotational frequency (post-hoc)")]:
        for sc in ["B", "C", "BC"]:
            r = us.loc[(us_, sc, "llm+vista")]
            put(f"UnitSilent{tag}{sc}", r.silent, "{:.4f}"); put(f"UnitAcc{tag}{sc}", r.accuracy)
            put(f"UnitRepWrong{tag}{sc}", int(r.repairs_wrong), "{:d}"); put(f"UnitRep{tag}{sc}", int(r.repairs), "{:d}")
        r = us.loc[(us_, "BC", "llm+vista_angleabstain")]; put(f"UnitSilentAngle{tag}", r.silent, "{:.4f}"); put(f"UnitCovAngle{tag}", pct(r.value_cov))
    od = pd.read_csv(PH / "order_dependence.csv").set_index("variant")
    put("OrderDiff", int(od.loc["llm+vista_reversed"].decisions_differ_all), "{:d}")
    put("OrderTotal", int(od.loc["llm+vista_reversed"].decisions_total), "{:d}")
    put("OrderIndDiff", int(od.loc["llm+vista_orderind"].decisions_differ_all), "{:d}")
    put("OrderIndRevDiff", int(od.loc["llm+vista_orderind_reversed"].decisions_differ_all), "{:d}")
    ind = pd.read_csv(PH / "industrial_robustness.csv")
    def ir(group, value, m, met="silent"):
        r = ind[(ind.group == group) & (ind.value == value) & (ind.method == m)]
        return r[met].iloc[0] if len(r) else np.nan
    put("IndDocSilentVista", ir("reference", "documented only", "llm+vista")); put("IndDocSilentLLM", ir("reference", "documented only", "llm"))
    put("IndDocSilentTwoV", ir("reference", "documented only", "llm+tv_pass"))
    put("IndDocN", int(ind[(ind.group == "reference") & (ind.value == "documented only")].decisions.iloc[0]), "{:d}")
    put("IndNoFlagSilentVista", ir("exclusion", "no focus flag", "llm+vista")); put("IndNoFlagSilentLLM", ir("exclusion", "no focus flag", "llm"))
    put("IndNoFlagN", int(ind[(ind.group == "exclusion") & (ind.value == "no focus flag")].decisions.iloc[0]), "{:d}")
    lo = ind[(ind.group == "leave-one-family-out")]
    put("LofoVistaMin", lo[lo.method == "llm+vista"].silent.min()); put("LofoVistaMax", lo[lo.method == "llm+vista"].silent.max())
    put("LofoLLMMin", lo[lo.method == "llm"].silent.min()); put("LofoLLMMax", lo[lo.method == "llm"].silent.max())
    put("LofoTwoVMin", lo[lo.method == "llm+tv_pass"].silent.min()); put("LofoTwoVMax", lo[lo.method == "llm+tv_pass"].silent.max())
    fam = ind[ind.group == "family"]
    put("FamVistaMax", fam[fam.method == "llm+vista"].silent.max()); put("FamLLMMin", fam[fam.method == "llm"].silent.min())
    put("FamLLMMax", fam[fam.method == "llm"].silent.max())
    put("FamAccVistaMin", fam[fam.method == "llm+vista"].accuracy.min()); put("FamAccVistaMax", fam[fam.method == "llm+vista"].accuracy.max())
    put("IndAmbCovVista", pct(ir("evidence_status", "ambiguous", "llm+vista", "value_cov")))
    put("IndInfCovVista", pct(ir("evidence_status", "inferred", "llm+vista", "value_cov")))
    put("IndDocCovVista", pct(ir("evidence_status", "documented", "llm+vista", "value_cov")))
    # Valentine (A): gate and failure decomposition
    phd = load(str(ROOT / "experiments/processed_outputs/posthoc_pint.csv")); phd = phd[~phd.method.str.contains("#r")]
    a = phd[phd.dataset == "A"]
    for key, m in [("LLM", "llm"), ("Vista", "llm+vista"), ("Gate", "llm+vista_gate"), ("TwoV", "llm+tv_pass")]:
        put(f"AAcc{key}", a[a.method == m].correct.mean())
    v = a[a.method == "llm+vista"]; l = a[a.method == "llm"].set_index(["pair_id", "target", "model"]).correct
    ab = v[v.outcome == "ABSTAIN"].set_index(["pair_id", "target", "model"])
    rj = v[v.outcome == "REJECT"].set_index(["pair_id", "target", "model"])
    put("AAbstN", len(ab), "{:d}"); put("ARejN", len(rj), "{:d}")
    put("AAbstLLMCorrect", pct(l.reindex(ab.index).mean())); put("ARejLLMCorrect", pct(l.reindex(rj.index).mean()))
    for sc in ["B", "C"]:
        put(f"GateSame{sc}", "yes" if (phd[(phd.dataset == sc) & (phd.method == "llm+vista_gate")].sort_values(["pair_id", "target", "model"]).outcome.values
                                       == phd[(phd.dataset == sc) & (phd.method == "llm+vista")].sort_values(["pair_id", "target", "model"]).outcome.values).all() else "no")
FX = ROOT / "results/posthoc/fix_sensitivity.csv"
if FX.exists():
    fx = pd.read_csv(FX).set_index(["config", "scope", "method"])
    put("ParserFalseRej", int(fx.loc[("frozen (T1)", "BC", "llm+vista")].rejects_of_correct_llm), "{:d}")
    for tag, cfg in [("ParserFix", "unit-parser fix"), ("AllFix", "all fixes")]:
        if (cfg, "BC", "llm+vista") in fx.index:
            for sc in ["B", "C", "BC"]:
                r = fx.loc[(cfg, sc, "llm+vista")]; t2 = fx.loc[(cfg, sc, "llm+tv_pass")]
                suf = "" if sc == "BC" else sc
                put(f"Silent{tag}{suf}", r.silent); put(f"Acc{tag}{suf}", r.accuracy); put(f"Compl{tag}{suf}", pct(r.completeness))
                put(f"ValCov{tag}{suf}", pct(r.value_cov)); put(f"SilentTwoV{tag}{suf}", t2.silent); put(f"ComplTwoV{tag}{suf}", pct(t2.completeness))
            put(f"FalseRej{tag}", int(fx.loc[(cfg, "BC", "llm+vista")].rejects_of_correct_llm), "{:d}")
FR = ROOT / "results/fresh/fresh_summary.csv"
if FR.exists():
    fr = pd.read_csv(FR).set_index("method")
    TIER, SRC = "T3", "results/fresh/fresh_summary.csv <- data/processed/dataset_a_fresh"
    put("FreshN", int(fr.loc["lexical"].n), "{:d}")
    for key, m in [("Lex", "lexical"), ("LexVista", "lexical+vista"), ("LexGate", "lexical+vista_gate"), ("Cupid", "cupid")]:
        put(f"FreshAcc{key}", fr.loc[m].accuracy)
    put("FreshRejLexVista", int(round(fr.loc["lexical+vista"].reject * fr.loc["lexical+vista"].n)), "{:d}")
# ---------------- final validation round: metric reconciliation (T2), v2 exploratory (V2-EXP), dataset S (S-EXP) ----
MR = ROOT / "results/metric_reconciliation"
if (MR / "decomposition.csv").exists():
    TIER, SRC = "T2", "results/metric_reconciliation/*.csv <- experiments/processed_outputs/posthoc_pint.csv"
    dc = pd.read_csv(MR / "decomposition.csv").set_index(["scope", "method"])
    for lab, k in [("Direct LLM (B3)", "LLM"), ("VISTA v1", "Vista"), ("B8 two-valued", "TwoV")]:
        r = dc.loc[("B+C", lab)]
        put(f"CellCorrExp{k}BC", pct(r.cell_correct_per_expected)); put(f"CellWrongReqExp{k}BC", pct(r.cell_wrong_required_per_expected))
        put(f"CellMissReqExp{k}BC", pct(r.cell_missing_per_expected)); put(f"CellSpurExp{k}BC", pct(r.cell_spurious_per_expected))
        put(f"SelRiskConv{k}BC", r.selective_risk_conventional); put(f"SelRiskOld{k}BC", r["selective_risk_old_(wrong/committed)"])
    put("OldCellWrongLLMBC", pct(dc.loc[("B+C", "Direct LLM (B3)")]["OLD_cells_wrong_per_expected_(incl_spurious)"]))
    no = pd.read_csv(MR / "no_output_rescoring.csv").set_index(["scope", "method"])
    r = no.loc[("B+C", "Direct LLM (B3)")]
    put("NoOutputBC", int(r.no_output_decisions), "{:d}")
    put("NoOutputAccDropBC", f"{100 * (r.accuracy_as_reported - r.accuracy_no_output_incorrect):.1f}")
    oc = pd.read_csv(MR / "outcome_scoring.csv")
    put("NoOutputCreditedBC", int(oc[(oc.method == "Direct LLM (B3)") & (oc.outcome == "NO_MATCH")].no_output_scored_correct.iloc[0]), "{:d}")
    mc = pd.read_csv(MR / "matched_coverage.csv")
    for sc, sk in [("B", "B"), ("C", "C"), ("B+C", "BC")]:
        x = mc[(mc.scope == sc) & mc["mode"].str.startswith("pooled")].set_index("thresholded")
        put(f"MatchedCov{sk}", pct(x["target_cov(VISTA)"].iloc[0]))
        put(f"MatchedSilentLLM{sk}", x.loc["Direct LLM (B3)"].silent); put(f"MatchedSilentTwoV{sk}", x.loc["B8 two-valued"].silent)
        put(f"MatchedSilentVista{sk}", x.loc["B8 two-valued"].VISTA_silent)
        put(f"MatchedSelRiskLLM{sk}", x.loc["Direct LLM (B3)"].selective_risk); put(f"MatchedSelRiskTwoV{sk}", x.loc["B8 two-valued"].selective_risk)
        put(f"MatchedSelRiskVista{sk}", x.loc["B8 two-valued"].VISTA_selective_risk)
V2X = ROOT / "results/v2/exploratory_BC"
if (V2X / "summary.csv").exists():
    TIER, SRC = "V2-EXP", "results/v2/exploratory_BC/*.csv <- experiments/processed_outputs/v2_exploratory_BC.csv (exploratory)"
    sm = pd.read_csv(V2X / "summary.csv").set_index(["scope", "key"])
    for sc, sk in [("B", "B"), ("C", "C"), ("B+C", "BC")]:
        for key, k in [("direct", "LLM"), ("b8", "TwoV"), ("vista_v1", "Vone"), ("vista_v2", "Vtwo"), ("vista_v2_dimensional", "VtwoDim")]:
            r = sm.loc[(sc, key)]
            put(f"XSilent{k}{sk}", r.silent); put(f"XCompl{k}{sk}", pct(r.completeness)); put(f"XSelRisk{k}{sk}", r.sel_risk)
    pr = pd.read_csv(V2X / "paired.csv")
    for sc, sk in [("B", "B"), ("C", "C"), ("B+C", "BC")]:
        r = pr[(pr.scope == sc) & (pr.key == "vista_v2-b8") & (pr.metric == "silent")].iloc[0]
        put(f"XDiffSilentVtwoTwoV{sk}", r["diff"]); put(f"XDiffSilentVtwoTwoVLo{sk}", r.lo); put(f"XDiffSilentVtwoTwoVHi{sk}", r.hi)
        put(f"XPermVtwoTwoV{sk}", r.p_perm)
    be = pd.read_csv(V2X / "break_even.csv")
    for sc, sk in [("B", "B"), ("C", "C"), ("B+C", "BC")]:
        r = be[(be.scope == sc) & (be.key == "vista_v2-b8")].iloc[0]
        put(f"XBreakEvenVtwoTwoV{sk}", r.break_even, "{:.1f}"); put(f"XBreakEvenLo{sk}", r.lo, "{:.1f}"); put(f"XBreakEvenHi{sk}", r.hi, "{:.1f}")
SX = ROOT / "results/v2/S_offline/lexical/summary.csv"
if SX.exists():
    TIER, SRC = "S-EXP", "results/v2/S_offline/lexical/*.csv <- data/fresh/synthetic (lexical proposer, exploratory)"
    ss = pd.read_csv(SX).set_index("key")
    put("SN", int(ss.loc["vista_v2"].decisions), "{:d}")
    for key, k in [("direct", "Lex"), ("b8", "TwoV"), ("vista_v1", "Vone"), ("vista_v2", "Vtwo")]:
        put(f"SSilent{k}", ss.loc[key].silent); put(f"SCompl{k}", pct(ss.loc[key].completeness))
    bs = pd.read_csv(SX.parent / "break_even.csv")
    r = bs[bs.key == "vista_v2-b8"].iloc[0]
    put("SBreakEvenVtwoTwoV", r.break_even, "{:.1f}"); put("SBreakEvenLo", r.lo, "{:.1f}"); put("SBreakEvenHi", r.hi, "{:.1f}")
# write
lines = ["% AUTO-GENERATED by scripts/generate_numbers.py -- do not edit"]
for k, val in N.items():
    k2 = "".join(ch for ch in k if ch.isalpha())
    lines.append(f"\\newcommand{{\\n{k2}}}{{{val}}}")
(ROOT / "manuscript/numbers.tex").write_text("\n".join(lines) + "\n")
(ROOT / "results/numbers.json").write_text(json.dumps(N, indent=1))
(ROOT / "results/numbers_provenance.json").write_text(json.dumps({k: {"tier": t, "source": s} for k, (t, s) in META.items()}, indent=1))
print(len(N), "numbers written")
