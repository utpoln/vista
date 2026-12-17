"""Tune the acceptance thresholds of the lexical/embedding/Cupid baselines on development pairs only
(Dataset C dev + Dataset B dev), maximising decision accuracy. Writes configs/baseline_thresholds.json."""
import json, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "src"))
from vista.schema import Schema
from vista.pairs import load_pairs, load_gold, load_instances
from vista.matching import baselines as BL
from vista.evaluation.metrics import score_decision
import yaml

cfg = yaml.safe_load(open(ROOT / "configs/models.yaml"))
emb = BL.Embedder(ROOT / "experiments/raw_outputs/embedding_cache", cfg["embedding_model"])
pairs = load_pairs("dev,B:dev")
grid = np.round(np.arange(0.0, 1.0001, 0.02), 2)
res = {}
for name, fn in [("lexical", lambda s, t, th: BL.lexical(s, t, th)), ("embedding", lambda s, t, th: BL.embedding(s, t, emb, th)),
                 ("cupid", lambda s, t, th: BL.cupid(s, t, th))]:
    acc = []
    for th in grid:
        c = n = 0
        for p in pairs:
            s, t = Schema.from_dict(p["source"]), Schema.from_dict(p["target"]); g = load_gold(p["pair_id"]); inst = load_instances(p)
            for m in fn(s, t, th):
                sc = score_decision("ACCEPT" if m.source else "NO_MATCH", m.source, m.transform.to_dict(), g[m.target], inst)
                c += sc["corr_ok"]; n += 1
        acc.append(c / n)
    best = float(grid[int(np.argmax(acc))]); res[name] = best
    print(name, "best thr", best, "dev correspondence accuracy", round(max(acc), 3))
(ROOT / "configs/baseline_thresholds.json").write_text(json.dumps(res, indent=1))
