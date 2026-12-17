"""Absence class of every Tier 2 NO_MATCH reference (proposed Amendment 2, Addendum A). Classification only; the
references are not changed. Classes: naturally_absent | documented_but_empty | deliberately_withheld.
usage: .venv/bin/python -I scripts/objective_reference/build_absence_classes.py"""
import csv, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_spotcheck_evidence as E  # noqa: E402  (NM table and provider-file reader)

NAME = {"a": "naturally_absent", "b": "documented_but_empty", "c": "deliberately_withheld"}
prov = E.provider_columns()
ref = json.loads((ROOT / "final_validation/VERIFIED_REFERENCE_MAPPINGS.json").read_text())["references"]
rows = []
for pid, v in ref.items():
    for t, g in v.items():
        if g["sources"]:
            continue
        entry = E.NM[(pid, t)]; b = entry[0]; col = entry[2] if len(entry) > 2 else None
        pv = prov.get(pid, {})
        rows.append({"pair_id": pid, "target": t, "absence_class": NAME[b],
                     "provider_column": col or "", "provider_nonempty_values": (pv.get(col, "absent") if col else ""),
                     "provider_rows": pv.get("__rows__", "") if col else "",
                     "evidence": "final_validation/MISSING_REFERENCE_EVIDENCE_AUDIT.md" if not g.get("evidence_citation") else g["evidence_citation"]})
assert len(rows) == 32 and sum(r["absence_class"] == "deliberately_withheld" for r in rows) == 3
with open(ROOT / "final_validation/NO_MATCH_ABSENCE_CLASSES.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, list(rows[0])); w.writeheader(); w.writerows(rows)
from collections import Counter
print(Counter(r["absence_class"] for r in rows)); print([ (r["pair_id"], r["target"], r["provider_column"], r["provider_nonempty_values"]) for r in rows if r["absence_class"] != "naturally_absent"])
