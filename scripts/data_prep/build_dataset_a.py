"""Build Dataset A from the Valentine benchmark (Koutras et al., ICDE 2021; Zenodo 10.5281/zenodo.5084605, CC BY 4.0).
One noisy-schema pair per independent source family (ChEMBL, OpenData, TPC-DI, Wikidata) and two
Magellan real-world pairs (identical column names; sanity check). Reference mappings are Valentine's own.
Only schema-level information visible to all methods: column name, inferred datatype, 3 sample values."""
import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
V = ROOT / "data/raw/valentine/Valentine-datasets"
OUT_S = ROOT / "data/processed/dataset_a"; OUT_G = ROOT / "data/ground_truth"
PAIRS = [("chembl", "ChEMBL/Unionable/assays_horizontal_0_ac3_av"), ("opendata", "OpenData/Unionable/miller2_horizontal_0_ac3_av"),
         ("tpcdi", "TPC-DI/Unionable/prospect_horizontal_0_ac3_av"), ("wikidata", "Wikidata/Musicians/Musicians_unionable"),
         ("magellan_dblp_acm", "Magellan/dblp_acm"), ("magellan_beer", "Magellan/beeradvo_ratebeer")]


def dtype(s):
    if pd.api.types.is_numeric_dtype(s): return "float" if pd.api.types.is_float_dtype(s) else "integer"
    return "string"


def attrs(df):
    out = []
    for c in df.columns:
        vals = [v for v in df[c].dropna().head(50).tolist()][:3]
        vals = [str(v)[:60] if isinstance(v, str) else (float(v) if isinstance(v, float) else (int(v) if hasattr(v, "__int__") and not isinstance(v, str) else v)) for v in vals]
        out.append({"name": str(c), "datatype": dtype(df[c]), "sample_values": vals})
    return out


def main():
    OUT_S.mkdir(parents=True, exist_ok=True)
    gold, idx = {}, []
    for fam, rel in PAIRS:
        d = V / rel
        src_csv = next(p for p in d.glob("*_source.csv")); tgt_csv = next(p for p in d.glob("*_target.csv"))
        mp = json.load(open(next(d.glob("*_mapping.json"))))["matches"]
        s, t = pd.read_csv(src_csv, low_memory=False, nrows=2000), pd.read_csv(tgt_csv, low_memory=False, nrows=2000)
        if fam.startswith("magellan"):
            s = s[s.iloc[:, 0].astype(str) != s.columns[0]]  # drop duplicated header row present in Magellan files
        pair = {"pair_id": f"A_{fam}", "dataset": "A", "family": fam, "split": "test",
                "source": {"schema_id": f"A_{fam}_source", "role": "source", "family": fam, "description": None, "attributes": attrs(s)},
                "target": {"schema_id": f"A_{fam}_target", "role": "target", "family": fam, "description": None, "attributes": attrs(t)}}
        (OUT_S / f"A_{fam}.json").write_text(json.dumps(pair, indent=1, ensure_ascii=False, default=str))
        g = {str(c): {"sources": [], "src_unit": None, "reduce": None, "status": "documented", "tags": ["valentine"], "rationale": "no Valentine match", "ops": None, "target_unit": None} for c in t.columns}
        for m in mp:
            g[str(m["target_column"])]["sources"].append(str(m["source_column"]))
            g[str(m["target_column"])]["rationale"] = "Valentine reference mapping"
        gold[f"A_{fam}"] = g
        idx.append({"pair_id": f"A_{fam}", "family": fam, "n_source": s.shape[1], "n_target": t.shape[1], "n_matches": len(mp)})
    (OUT_G / "dataset_a_gold.json").write_text(json.dumps(gold, indent=1))
    pd.DataFrame(idx).to_csv(OUT_S / "index.csv", index=False); print(pd.DataFrame(idx))


if __name__ == "__main__":
    main()
