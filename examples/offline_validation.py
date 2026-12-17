"""Offline example: VISTA's deterministic validation layer with no LLM at all.

A lexical (name-similarity) matcher proposes mappings for the public confirmatory pairs;
VISTA v2 validates every proposal. Each mapping is executed on held-out sample rows and scored
against the reference. Needs no network, no model and no API key; the output is identical on
every run. The totals are illustrative (all scored targets, lexical proposer); they are not
the paper's confirmatory metrics, which use the LLM proposers and documentation-determined targets.

    python examples/offline_validation.py [--pairs "I:fresh,S:fresh"]
"""
import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path

os.environ.setdefault("VISTA_VERSION", "2")          # VISTA v2 unit parser (must be set before importing vista)
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from vista.evaluation.metrics import score_decision         # noqa: E402
from vista.matching import baselines as BL                   # noqa: E402
from vista.pairs import load_gold, load_instances, load_pairs   # noqa: E402
from vista.schema import Schema                               # noqa: E402
from vista.validation.engine import Vista, VistaConfig        # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pairs", default="I:fresh,S:fresh")
    a = ap.parse_args()
    thr = json.loads((ROOT / "configs/baseline_thresholds.json").read_text())["lexical"]
    tot = {k: Counter() for k in ("lexical alone", "lexical + VISTA v2")}
    outcomes = Counter()
    pairs = load_pairs(a.pairs)
    for pair in pairs:
        src, tgt = Schema.from_dict(pair["source"]), Schema.from_dict(pair["target"])
        gold, rows = load_gold(pair["pair_id"]), load_instances(pair)
        proposals = BL.lexical(src, tgt, thr)
        vista = Vista(src, tgt, VistaConfig.v2())
        for m, d in zip(proposals, vista.run(proposals)):
            g = gold[m.target]
            if g.get("status") == "indeterminate":
                continue
            outcomes[d.outcome] += 1
            for name, res in (("lexical alone", score_decision("ACCEPT" if m.source else "NO_MATCH", m.source,
                                                                  m.transform.to_dict(), g, rows)),
                              ("lexical + VISTA v2", score_decision(d.outcome, d.final_source, d.final_transform, g, rows))):
                c = tot[name]
                c["decisions"] += 1; c["wrong"] += res["silent_error"]
                c["required"] += bool(g["sources"]); c["correct_required"] += res["correct"] and bool(g["sources"])
    print(f"{len(pairs)} schema pairs, {tot['lexical alone']['decisions']} target decisions (no LLM, no network)\n")
    print(f"{'':20}{'silent error rate':>19}{'completeness':>14}")
    for name, c in tot.items():
        print(f"{name:20}{c['wrong'] / c['decisions']:>19.3f}{c['correct_required'] / c['required']:>14.3f}")
    print("\nVISTA v2 outcomes:", ", ".join(f"{k} {v}" for k, v in sorted(outcomes.items())))
    print("silent error rate = wrong values written / decisions; completeness = correct values / values required")
    return 0


if __name__ == "__main__":
    sys.exit(main())
