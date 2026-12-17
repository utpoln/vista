"""Tier T3: fresh Valentine pairs never inspected during development or the correction round.
The five Magellan subsets not used in Dataset A; built with exactly the Dataset A procedure
(column name, inferred datatype, 3 sample values; Valentine's own reference mappings). Created after
the post-hoc code was frozen (git tag posthoc-freeze)."""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_dataset_a import V, attrs  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT_S = ROOT / "data/processed/dataset_a_fresh"
OUT_G = ROOT / "data/ground_truth/dataset_a_fresh_gold.json"
PAIRS = [("magellan_amazon_google", "Magellan/amazon_google_exp"), ("magellan_dblp_scholar", "Magellan/dblp_scholar"),
         ("magellan_fodors_zagats", "Magellan/fodors_zagats"), ("magellan_itunes_amazon", "Magellan/itunes_amazon"),
         ("magellan_walmart_amazon", "Magellan/walmart_amazon")]


def main():
    OUT_S.mkdir(parents=True, exist_ok=True)
    gold, idx = {}, []
    for fam, rel in PAIRS:
        d = V / rel
        src_csv = next(d.glob("*_source.csv")); tgt_csv = next(d.glob("*_target.csv"))
        mp = json.load(open(next(d.glob("*_mapping.json"))))["matches"]
        s, t = pd.read_csv(src_csv, low_memory=False, nrows=2000), pd.read_csv(tgt_csv, low_memory=False, nrows=2000)
        s = s[s.iloc[:, 0].astype(str) != s.columns[0]]
        pid = f"F_{fam}"
        pair = {"pair_id": pid, "dataset": "F", "family": fam, "split": "fresh",
                "source": {"schema_id": f"{pid}_source", "role": "source", "family": fam, "description": None, "attributes": attrs(s)},
                "target": {"schema_id": f"{pid}_target", "role": "target", "family": fam, "description": None, "attributes": attrs(t)}}
        (OUT_S / f"{pid}.json").write_text(json.dumps(pair, indent=1, ensure_ascii=False, default=str))
        g = {str(c): {"sources": [], "src_unit": None, "reduce": None, "status": "documented", "tags": ["valentine"],
                      "rationale": "no Valentine match", "ops": None, "target_unit": None} for c in t.columns}
        for m in mp:
            g[str(m["target_column"])]["sources"].append(str(m["source_column"]))
            g[str(m["target_column"])]["rationale"] = "Valentine reference mapping"
        gold[pid] = g
        idx.append({"pair_id": pid, "n_source": s.shape[1], "n_target": t.shape[1], "n_matches": len(mp)})
    OUT_G.write_text(json.dumps(gold, indent=1))
    print(pd.DataFrame(idx).to_string())


if __name__ == "__main__":
    main()
