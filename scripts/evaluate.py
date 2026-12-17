"""Apply every method to every pair from cached LLM outputs and score each decision.

Deterministic given the cache: no LLM request is issued here (missing cache entries are
recorded as inference failures => all targets 'no output').

usage: python scripts/evaluate.py --pairs pilot --out experiments/processed_outputs/pilot_decisions.csv [--models ...]
"""
from __future__ import annotations

import argparse
import os
import json
import sys
import time
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from vista.schema import Schema, Mapping, Transform  # noqa: E402
from vista.pairs import load_pairs, load_gold, load_instances  # noqa: E402
from vista.inference.client import MindRouterClient  # noqa: E402
from vista.inference.prompts import mapping_messages, verify_messages, extract_json, parse_mappings  # noqa: E402
from vista.validation.engine import Vista, VistaConfig  # noqa: E402
from vista.validation.constraints import ALL_CONSTRAINTS  # noqa: E402
from vista.matching import baselines as BL  # noqa: E402
from vista.evaluation.metrics import score_decision, downstream_cells  # noqa: E402

CACHE = ROOT / "experiments/raw_outputs/llm_cache"
THR = json.loads((ROOT / "configs/baseline_thresholds.json").read_text()) if (ROOT / "configs/baseline_thresholds.json").exists() else {"lexical": 0.6, "embedding": 0.6}


def cached_llm(model, params, msgs, repeat):
    key = MindRouterClient.key_for(model, msgs, dict(params, repeat_index=repeat))
    p = CACHE / model.replace("/", "_").replace(":", "-") / f"{key}.json"
    if not p.exists():
        return None, "missing"
    rec = json.loads(p.read_text())
    return (rec.get("content") if rec.get("status") == "ok" else None), rec.get("status")


def raw_outputs(maps):
    return [("ACCEPT" if m.source else "NO_MATCH", m.source, m.transform.to_dict(), m.confidence, 0.0) for m in maps]


def vista_outputs(src, tgt, maps, cfg):
    v = Vista(src, tgt, cfg)
    t0 = time.perf_counter()
    decs = v.run(maps)
    out = []
    for m, d in zip(maps, decs):
        out.append((d.outcome, d.final_source, d.final_transform, m.confidence, d.runtime_ms, d.repair,
                    ";".join(d.unmet_obligations), json.dumps(d.statuses)))
    return out


ABLATIONS = {
    "vista": VistaConfig(),
    "vista_norepair": VistaConfig(repair_conversion=False, repair_alternative=False),
    "vista_closedworld": VistaConfig(closed_world=True),
    "vista_noobligations": VistaConfig(use_obligations=False),
    "vista_noconvrepair": VistaConfig(repair_conversion=False),
    "vista_noaltrepair": VistaConfig(repair_alternative=False),
}
for c in ALL_CONSTRAINTS:
    ABLATIONS[f"vista_minus_{c}"] = VistaConfig(enabled=[x for x in ALL_CONSTRAINTS if x != c])

# Correction-round variants (tier T2, post-hoc). Selected with --posthoc; never mixed into T1 outputs.
POSTHOC = {
    "vista": VistaConfig(),
    "vista_norepair": VistaConfig(repair_conversion=False, repair_alternative=False),
    "vista_noobligations": VistaConfig(use_obligations=False),
    "tv_pass": VistaConfig(closed_world=True),                      # = full-strength two-valued, UNK -> pass
    "tv_pass_norepair": VistaConfig(closed_world=True, repair_conversion=False, repair_alternative=False),
    "tv_fail": VistaConfig(unknown_as_violation=True),              # full-strength two-valued, UNK -> fail
    "vista_gate": VistaConfig(applicability_gate=True),
    "vista_angleabstain": VistaConfig(angle_ambiguity_abstain=True),
    "vista_orderind": VistaConfig(order_independent=True),
}

# VISTA v2 (final validation round). Selected with --v2 and VISTA_VERSION=2 (process-wide unit parsing).
# The two-valued baselines share every v2 component (parser, repair, gate) and differ only in UNK handling.
V2 = {
    "vista_v2": VistaConfig.v2(),
    "vista_v2_dimensional": VistaConfig.v2(obligation_policy="dimensional"),
    "vista_v2_norepair": VistaConfig.v2(repair_conversion=False, repair_alternative=False),
    "tv_pass_v2": VistaConfig.v2(closed_world=True),
    "tv_pass_norepair_v2": VistaConfig.v2(closed_world=True, repair_conversion=False, repair_alternative=False),
    "tv_fail_v2": VistaConfig.v2(unknown_as_violation=True),
}


def vista_outputs_reversed(src, tgt, maps, cfg):
    """Run VISTA with the target list reversed and map decisions back (order-dependence check)."""
    out = vista_outputs(src, tgt, list(reversed(maps)), cfg)
    return list(reversed(out))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--models", default=None)
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--no-ablations", action="store_true")
    ap.add_argument("--no-embedding", action="store_true")
    ap.add_argument("--posthoc", action="store_true", help="T2 variants only (see POSTHOC)")
    ap.add_argument("--v2", action="store_true", help="VISTA v2 variants only (see V2); requires VISTA_VERSION=2")
    a = ap.parse_args()
    if a.v2 != (os.environ.get("VISTA_VERSION", "1") == "2"):
        sys.exit("--v2 and VISTA_VERSION=2 must be used together (unit parsing is process-wide)")
    cfg = yaml.safe_load(open(ROOT / "configs/models.yaml"))
    mods = {m["id"]: m for m in cfg["models"]}
    sel = [] if a.models == "none" else (a.models.split(",") if a.models else list(mods))
    emb = None if a.no_embedding else BL.Embedder(ROOT / "experiments/raw_outputs/embedding_cache", cfg["embedding_model"])
    rows, fails = [], []
    for pair in load_pairs(a.pairs):
        src, tgt = Schema.from_dict(pair["source"]), Schema.from_dict(pair["target"])
        gold, inst = load_gold(pair["pair_id"]), load_instances(pair)
        methods = {}  # name -> (model, outputs)
        methods["exact"] = ("-", raw_outputs(BL.exact_name(src, tgt)))
        lex = BL.lexical(src, tgt, THR["lexical"])
        methods["lexical"] = ("-", raw_outputs(lex))
        methods["lexical+vista"] = ("-", vista_outputs(src, tgt, lex, VistaConfig()))
        if a.v2:  # v1 configurations are not run under the v2 parser
            del methods["lexical+vista"]
            methods["lexical+vista_v2"] = ("-", vista_outputs(src, tgt, lex, V2["vista_v2"]))
            methods["lexical+tv_pass_v2"] = ("-", vista_outputs(src, tgt, lex, V2["tv_pass_v2"]))
        if a.posthoc:
            methods["lexical+vista_gate"] = ("-", vista_outputs(src, tgt, lex, POSTHOC["vista_gate"]))
        if emb is not None:
            em = BL.embedding(src, tgt, emb, THR["embedding"])
            methods["embedding"] = ("-", raw_outputs(em))
            if a.v2:
                methods["embedding+vista_v2"] = ("-", vista_outputs(src, tgt, em, V2["vista_v2"]))
            else:
                methods["embedding+vista"] = ("-", vista_outputs(src, tgt, em, VistaConfig()))
            if a.posthoc:
                methods["embedding+vista_gate"] = ("-", vista_outputs(src, tgt, em, POSTHOC["vista_gate"]))
        try:
            cu = BL.cupid(src, tgt, THR.get("cupid", 0.0))
            methods["cupid"] = ("-", raw_outputs(cu))
            if a.v2:
                methods["cupid+vista_v2"] = ("-", vista_outputs(src, tgt, cu, V2["vista_v2"]))
                methods["cupid+tv_pass_v2"] = ("-", vista_outputs(src, tgt, cu, V2["tv_pass_v2"]))
        except Exception as e:  # noqa: BLE001
            fails.append({"pair_id": pair["pair_id"], "method": "cupid", "error": str(e)[:200]})
        for model in sel:
            params = dict(cfg["common_params"], **mods[model]["params"])
            for rep in range(a.repeats):
                sfx = "" if rep == 0 else f"#r{rep}"
                content, st = cached_llm(model, params, mapping_messages(src, tgt), rep)
                obj = extract_json(content)
                maps, diag = parse_mappings(obj, tgt, "llm")
                if obj is None:
                    fails.append({"pair_id": pair["pair_id"], "model": model, "stage": "map", "status": st, "repeat": rep})
                methods[f"llm{sfx}|{model}"] = (model, raw_outputs(maps))
                methods[f"llm+b5{sfx}|{model}"] = (model, [(o, s, t, None, 0.0) for o, s, t in BL.two_valued_validator(src, tgt, maps)])
                if a.v2:
                    variants = V2.items()
                elif a.posthoc:
                    variants = POSTHOC.items()
                elif not a.no_ablations and rep == 0:
                    variants = ABLATIONS.items()
                else:
                    variants = [("vista", ABLATIONS["vista"]), ("vista_norepair", ABLATIONS["vista_norepair"])]
                for an, acfg in variants:
                    methods[f"llm+{an}{sfx}|{model}"] = (model, vista_outputs(src, tgt, maps, acfg))
                if a.posthoc:
                    methods[f"llm+vista_reversed{sfx}|{model}"] = (model, vista_outputs_reversed(src, tgt, maps, VistaConfig()))
                    methods[f"llm+vista_orderind_reversed{sfx}|{model}"] = (model, vista_outputs_reversed(src, tgt, maps, POSTHOC["vista_orderind"]))
                vmaps = [Mapping(m.target, None, Transform(), None, [], "llm_verify:nomap") for m in maps]
                if obj is not None:
                    vc, vst = cached_llm(model, params, verify_messages(src, tgt, json.dumps(obj, ensure_ascii=False)), rep)
                    vobj = extract_json(vc)
                    if vobj is not None:
                        vmaps, _ = parse_mappings(vobj, tgt, "llm_verify")
                    else:
                        fails.append({"pair_id": pair["pair_id"], "model": model, "stage": "verify", "status": vst, "repeat": rep})
                        vmaps = maps  # verification failed: fall back to the initial mapping (documented)
                methods[f"llm_verify{sfx}|{model}"] = (model, raw_outputs(vmaps))
                methods[f"llm_verify+vista{sfx}|{model}"] = (model, vista_outputs(src, tgt, vmaps, VistaConfig()))
                if a.v2:
                    methods[f"llm_verify+vista_v2{sfx}|{model}"] = (model, vista_outputs(src, tgt, vmaps, V2["vista_v2"]))
                if a.posthoc:
                    methods[f"llm_verify+vista_gate{sfx}|{model}"] = (model, vista_outputs(src, tgt, vmaps, POSTHOC["vista_gate"]))
        for mname, (model, outs) in methods.items():
            for tattr, o in zip(tgt.attributes, outs):
                outcome, fs, ftr = o[0], o[1], o[2]
                g = gold[tattr.name]
                sc = score_decision(outcome, fs, ftr, g, inst, probe_for_a=(pair["dataset"] == "A"))
                dc = downstream_cells(outcome, fs, ftr, g, inst) if inst else {}
                rows.append({"pair_id": pair["pair_id"], "dataset": pair["dataset"], "split": pair["split"],
                             "family": pair["family"], "target": tattr.name, "method": mname.split("|")[0],
                             "model": model, "outcome": outcome, "final_source": fs,
                             "final_transform": json.dumps(ftr) if ftr else None, "confidence": o[3],
                             "runtime_ms": o[4], "repair": o[5] if len(o) > 5 else None,
                             "unmet": o[6] if len(o) > 6 else None, "statuses": o[7] if len(o) > 7 else None,
                             "gold_sources": ";".join(g["sources"]), "gold_status": g["status"], "tags": ";".join(g["tags"]),
                             **sc, **dc})
        print(pair["pair_id"], "done", flush=True)
    df = pd.DataFrame(rows)
    df["unit_semantics"] = os.environ.get("VISTA_UNIT_SEMANTICS", "pint")
    df["tier"] = "V2" if a.v2 else ("T2" if a.posthoc else "T1")
    df["vista_version"] = int(os.environ.get("VISTA_VERSION", "1"))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(a.out, index=False)
    pd.DataFrame(fails).to_csv(str(a.out).replace(".csv", "_failures.csv"), index=False)
    print(len(df), "decision rows;", len(fails), "failures")


if __name__ == "__main__":
    main()
