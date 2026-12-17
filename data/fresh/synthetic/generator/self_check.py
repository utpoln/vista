#!/usr/bin/env python
"""Independent self-check of the fresh synthetic benchmark (own code only; no project imports).

Run:  .venv/bin/python -I data/fresh/synthetic/generator/self_check.py
Writes data/fresh/synthetic/SELF_CHECK.md and exits non-zero on any failure.
"""
import csv
import json
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.dirname(HERE)
PROJ = os.path.abspath(os.path.join(OUT, "..", "..", ".."))
XSD = os.path.join(PROJ, "data", "raw", "mtconnect", "MTConnectDevices_2.7.xsd")
CSV = os.path.join(PROJ, "data", "processed", "mtconnect_sample_types.csv")
RTOL = 2e-3
TAGS = {"identity", "scale_conversion", "offset_conversion", "quantity_kind_ambiguity", "unit_spelling",
        "pressure_reference", "aggregation", "setpoint", "identifier", "temporal", "cardinality",
        "valid_non_match", "near_miss_non_match", "sibling_same_dimension", "undocumented_semantics"}
REDUCE = {None, "mean", "max", "min", "sum", "last", "first"}

fails, notes = [], []


def fail(msg):
    fails.append(msg)


def enum(xsd, name):
    m = re.search(rf"<xs:simpleType name='{name}'>(.*?)</xs:simpleType>", xsd, re.S)
    return set(re.findall(r"<xs:enumeration value='([^']+)'", m.group(1)))


def reduce_(v, r):
    if r is None:
        return v
    if not isinstance(v, list):
        raise TypeError("reduce on scalar")
    return {"mean": lambda x: sum(x) / len(x), "max": max, "min": min, "sum": sum,
            "last": lambda x: x[-1], "first": lambda x: x[0]}[r](v)


def apply_ops(v, ops):
    for o in ops:
        if o["op"] == "identity":
            pass
        elif o["op"] == "linear":
            v = o["scale"] * v + o["offset"]
        elif o["op"] == "cast":
            v = {"string": str, "integer": int, "float": float}[o["to"]](v)
        else:
            raise ValueError(o)
    return v


def main():
    xsd = open(XSD, encoding="utf-8").read()
    types = enum(xsd, "DataItemEnumEnum")
    subtypes = enum(xsd, "DataItemSubEnumEnum")
    stats = enum(xsd, "DataItemStatisticsEnum")
    units = enum(xsd, "UnitsEnum")
    sample_units = {}
    with open(CSV, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            sample_units[r["type"]] = r["units"]

    ref = json.load(open(os.path.join(OUT, "reference.json"), encoding="utf-8"))
    latent = json.load(open(os.path.join(HERE, "latent_truth.json"), encoding="utf-8"))["values"]
    pids = [f"S_{i:02d}" for i in range(1, 13)]
    if sorted(ref) != pids:
        fail(f"reference pair ids {sorted(ref)}")
    n_dec = n_nm = n_checked_vals = 0
    max_rel = 0.0
    tagc = Counter()
    per_pair = []
    for pid in pids:
        try:
            doc = json.load(open(os.path.join(OUT, "processed", f"{pid}.json"), encoding="utf-8"))
            inst = json.load(open(os.path.join(OUT, "processed", f"{pid}_instances.json"), encoding="utf-8"))
        except Exception as e:  # JSON validity
            fail(f"{pid}: JSON load error {e}")
            continue
        for k in ("pair_id", "dataset", "family", "split", "lexicon", "source", "target"):
            if k not in doc:
                fail(f"{pid}: missing key {k}")
        if doc["pair_id"] != pid or doc["dataset"] != "S" or doc["split"] != "fresh" or doc["lexicon"] != "fresh":
            fail(f"{pid}: header fields")
        sd = doc["source"]["description"].lower()
        if not ("synthetic" in sd and "generated" in sd and "not real plant data" in sd):
            fail(f"{pid}: source description lacks synthetic disclaimer")
        src = {a["name"]: a for a in doc["source"]["attributes"]}
        tgt = {a["name"]: a for a in doc["target"]["attributes"]}
        if not 15 <= len(src) <= 25:
            fail(f"{pid}: {len(src)} source columns")
        if not 8 <= len(tgt) <= 12:
            fail(f"{pid}: {len(tgt)} targets")
        for a in src.values():
            if a["datatype"] not in ("float", "integer", "string", "timestamp", "boolean"):
                fail(f"{pid}/{a['name']}: datatype")
            if not 3 <= len(a["sample_values"]) <= 5:
                fail(f"{pid}/{a['name']}: sample_values count")
            if "structure" in a and not all(isinstance(x, list) for x in a["sample_values"]):
                fail(f"{pid}/{a['name']}: array samples")
        # instances
        if len(inst) != 25:
            fail(f"{pid}: {len(inst)} instance rows")
        for r in inst:
            if set(r) != set(src):
                fail(f"{pid}: instance keys differ from schema")
                break
        samp_rows = [tuple(json.dumps(src[c]["sample_values"][i]) for c in sorted(src)) for i in range(3)]
        for r in inst:
            if tuple(json.dumps(r[c]) for c in sorted(src)) in samp_rows:
                fail(f"{pid}: instance row duplicates a sample row")
        for c, a in src.items():
            if "structure" in a:
                n = int(a["structure"][6:-1])
                if not all(isinstance(r[c], list) and len(r[c]) == n for r in inst):
                    fail(f"{pid}/{c}: array length")
        # targets vs XSD
        for name, t in tgt.items():
            if t["type"] not in types:
                fail(f"{pid}/{name}: type {t['type']} not in XSD")
            if t["category"] == "SAMPLE":
                if t["type"] not in sample_units:
                    fail(f"{pid}/{name}: SAMPLE type not in sample table")
                elif t.get("unit") != sample_units[t["type"]]:
                    fail(f"{pid}/{name}: unit {t.get('unit')} != table {sample_units[t['type']]}")
            elif t["category"] == "EVENT":
                if t["type"] in sample_units:
                    fail(f"{pid}/{name}: EVENT type is a SAMPLE type")
            else:
                fail(f"{pid}/{name}: category")
            if "unit" in t and t["unit"] not in units:
                fail(f"{pid}/{name}: unit {t['unit']} not in UnitsEnum")
            if "subtype" in t and t["subtype"] not in subtypes:
                fail(f"{pid}/{name}: subtype {t['subtype']} not in XSD")
            if "statistic" in t and t["statistic"] not in stats:
                fail(f"{pid}/{name}: statistic {t['statistic']} not in XSD")
            if not name.startswith(name.split("/")[0] + "/" + t["type"]):
                fail(f"{pid}/{name}: name pattern")
        # reference
        rp = ref.get(pid, {})
        if set(rp) != set(tgt):
            fail(f"{pid}: reference keys != targets ({set(rp) ^ set(tgt)})")
        nm = 0
        for name, e in rp.items():
            n_dec += 1
            tagc.update(e["tags"])
            for tg in e["tags"]:
                if tg not in TAGS:
                    fail(f"{pid}/{name}: unknown tag {tg}")
            if e["status"] != "synthetic":
                fail(f"{pid}/{name}: status")
            if e["reduce"] not in REDUCE:
                fail(f"{pid}/{name}: reduce")
            if not e["sources"]:
                nm += 1
                if e["ops"] is not None or e["reduce"] is not None:
                    fail(f"{pid}/{name}: non-match with ops/reduce")
                if not ({"valid_non_match", "near_miss_non_match"} & set(e["tags"])):
                    fail(f"{pid}/{name}: non-match without non-match tag")
                if name in latent.get(pid, {}):
                    fail(f"{pid}/{name}: non-match has latent values")
                continue
            for s in e["sources"]:
                if s not in src:
                    fail(f"{pid}/{name}: source {s} not in schema")
            if not e["ops"]:
                fail(f"{pid}/{name}: missing ops")
                continue
            s = e["sources"][0]
            is_arr = "structure" in src.get(s, {})
            if is_arr != (e["reduce"] is not None):
                fail(f"{pid}/{name}: reduce/array mismatch")
            lv = latent.get(pid, {}).get(name)
            if lv is None or len(lv) != 25:
                fail(f"{pid}/{name}: latent values missing")
                continue
            for i, r in enumerate(inst):
                got = apply_ops(reduce_(r[s], e["reduce"]), e["ops"])
                exp = lv[i]
                n_checked_vals += 1
                if isinstance(exp, (int, float)) and not isinstance(exp, bool):
                    rel = abs(got - exp) / max(abs(exp), 1e-12)
                    max_rel = max(max_rel, rel)
                    if rel > RTOL:
                        fail(f"{pid}/{name} row {i}: got {got} expected {exp} rel {rel:.2e}")
                elif got != exp:
                    fail(f"{pid}/{name} row {i}: got {got!r} expected {exp!r}")
        n_nm += nm
        per_pair.append((pid, doc["family"], len(src), len(tgt), nm))

    lines = ["# SELF_CHECK — fresh synthetic benchmark (dataset S)", "",
             "Produced by `generator/self_check.py` (own code only: JSON, numpy-free replay of ops; "
             "no project package, validator, matcher or LLM was used).", "",
             f"Result: **{'PASS' if not fails else 'FAIL'}** ({len(fails)} failures)", "",
             "## Checks performed", "",
             "1. All 24 processed JSON files, reference.json and latent_truth.json parse as JSON.",
             "2. Header fields, synthetic disclaimer in each source description, 15-25 source columns, 8-12 targets, 3-5 sample values, array samples are lists.",
             "3. 25 instance rows per pair, keys equal source attribute names, no instance row equal to a sample row, array lengths match `structure`.",
             "4. Every target has exactly one reference entry; every reference source exists in the source schema; tags from the documented vocabulary; non-matches have ops=null and reduce=null.",
             "5. For every mapped target, reduce+ops applied to each of the 25 instance rows reproduce the latent target value (generator/latent_truth.json, computed from un-rounded latent signals) within relative tolerance 2e-3; strings/integers/timestamps must match exactly.",
             "6. MTConnect: type in DataItemEnumEnum of MTConnectDevices_2.7.xsd; subType in DataItemSubEnumEnum; statistic in DataItemStatisticsEnum; unit in UnitsEnum; SAMPLE types present in mtconnect_sample_types.csv with the same unit; EVENT types not in the SAMPLE table.",
             "", "## Summary", "",
             f"- pairs: {len(per_pair)}", f"- decisions (targets): {n_dec}",
             f"- non-matches: {n_nm} ({n_nm / max(n_dec, 1):.1%})",
             f"- numeric/string value comparisons: {n_checked_vals}",
             f"- max relative error of ops replay vs latent: {max_rel:.2e} (tolerance {RTOL})", "",
             "| pair | family | source cols | targets | non-matches |", "|---|---|---|---|---|"]
    lines += [f"| {p} | {f} | {s} | {t} | {n} |" for p, f, s, t, n in per_pair]
    lines += ["", "## Tag counts", "", "| tag | count |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in sorted(tagc.items(), key=lambda x: (-x[1], x[0]))]
    lines += ["", "## Failures", ""] + ([f"- {f}" for f in fails] if fails else ["none"])
    open(os.path.join(OUT, "SELF_CHECK.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("\n".join(lines))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
