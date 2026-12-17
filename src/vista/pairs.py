"""Loading schema pairs, reference annotations and instances by split."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIRS = {"A": ROOT / "data/processed/dataset_a", "B": ROOT / "data/processed/dataset_b", "C": ROOT / "data/synthetic/dataset_c",
        "F": ROOT / "data/processed/dataset_a_fresh",  # F: fresh Valentine pairs (tier T3, split "fresh")
        # final validation round (FROZEN_V2_PROTOCOL.md): pair ids start with the dataset letter
        "I": ROOT / "data/fresh/industrial/processed",   # I: fresh public industrial families (human-adjudicated reference)
        "S": ROOT / "data/fresh/synthetic/processed"}    # S: fresh synthetic stress tests (latent-world reference)
GOLD = {"A": ROOT / "data/ground_truth/dataset_a_gold.json", "B": ROOT / "data/ground_truth/dataset_b_gold.json",
        "C": ROOT / "data/ground_truth/dataset_c_gold.json", "F": ROOT / "data/ground_truth/dataset_a_fresh_gold.json",
        "I": ROOT / "data/fresh/industrial/reference_adjudicated.json",  # written only by import_fresh_annotations.py
        "S": ROOT / "data/fresh/synthetic/reference.json"}


def _all():
    out = []
    for ds, d in DIRS.items():
        if not d.exists():
            continue
        for f in sorted(d.glob(f"{ds}_*.json")):
            if f.name.endswith("_instances.json"):
                continue
            out.append(json.loads(f.read_text()))
    return out


def load_pairs(selector: str) -> list[dict]:
    """selector: comma list of tokens: 'pilot' (B dev + C pilot), 'test' (A + B test + C test),
    'dev' (C dev), 'A', 'B', 'C', 'B:test', or explicit pair ids."""
    allp = _all()
    sel = []
    for tok in selector.split(","):
        if tok == "pilot":
            sel += [p for p in allp if (p["dataset"] == "B" and p["split"] == "dev") or (p["dataset"] == "C" and p["split"] == "pilot")]
        elif tok == "test":
            sel += [p for p in allp if p["split"] == "test"]
        elif tok == "dev":
            sel += [p for p in allp if p["dataset"] == "C" and p["split"] == "dev"]
        elif tok in DIRS:
            sel += [p for p in allp if p["dataset"] == tok]
        elif ":" in tok:
            ds, sp = tok.split(":")
            sel += [p for p in allp if p["dataset"] == ds and p["split"] == sp]
        else:
            sel += [p for p in allp if p["pair_id"] == tok]
    seen, out = set(), []
    for p in sel:
        if p["pair_id"] not in seen:
            seen.add(p["pair_id"]); out.append(p)
    return out


def load_gold(pair_id: str) -> dict:
    """Reference for a pair. VISTA_GOLD_B may point to a human-reviewed Dataset B reference
    (written by scripts/import_human_review.py); the AI-prepared file is never modified."""
    import os
    f = GOLD[pair_id[0]]
    if pair_id[0] == "B" and os.environ.get("VISTA_GOLD_B"):
        f = Path(os.environ["VISTA_GOLD_B"])
    return json.loads(f.read_text())[pair_id]


def load_instances(pair: dict):
    f = DIRS[pair["dataset"]] / f"{pair['pair_id']}_instances.json"
    return json.loads(f.read_text()) if f.exists() else None
