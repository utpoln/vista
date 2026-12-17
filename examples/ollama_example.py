"""End-to-end example: a local LLM (Ollama) proposes a schema mapping, VISTA v2 validates it.

Pair: AI4I 2020 predictive-maintenance data (UCI, Dataset B) -> MTConnect 2.7 targets.
Each proposed mapping is executed on the pair's sample rows and scored against the reference.

    ollama pull llama3.1:8b          # once
    ollama serve                     # if the Ollama app is not already running
    python examples/ollama_example.py [--model llama3.1:8b] [--pair B_ai4i]

The response is cached (experiments/raw_outputs/ollama_cache/), so a second run makes no request.
Your numbers may differ from run to run and from the paper: model builds, quantization and the
inference engine all affect the LLM's proposals. VISTA's own decisions are deterministic.
"""
import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("VISTA_VERSION", "2")          # VISTA v2 unit parser (must be set before importing vista)
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from vista.evaluation.metrics import score_decision                    # noqa: E402
from vista.inference.prompts import extract_json, mapping_messages, parse_mappings   # noqa: E402
from vista.pairs import load_gold, load_instances, load_pairs           # noqa: E402
from vista.schema import Schema                                          # noqa: E402
from vista.validation.engine import Vista, VistaConfig                   # noqa: E402
from vista_backends.client import BackendClient, load_backend, study_params   # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default=None, help="study model id (default: the backend's default, llama3.1:8b)")
    ap.add_argument("--pair", default="B_ai4i")
    ap.add_argument("--backend", default=None, help="ollama (default) or mindrouter")
    ap.add_argument("--base-url", default=None)
    ap.add_argument("--cache-dir", default=None)
    a = ap.parse_args()

    backend = load_backend(a.backend, a.base_url, a.cache_dir)
    model = a.model or backend.default_model
    pair = load_pairs(a.pair)[0]
    src, tgt = Schema.from_dict(pair["source"]), Schema.from_dict(pair["target"])
    gold, rows = load_gold(pair["pair_id"]), load_instances(pair)

    print(f"Asking {model} on {backend.name} ({backend.base_url}) to map {len(src.attributes)} source columns "
          f"to {len(tgt.attributes)} MTConnect targets ...", flush=True)
    r = BackendClient(backend).chat(model, mapping_messages(src, tgt), study_params(model))
    if r.status != "ok":
        print(f"request failed: {r.status}: {r.error}")
        return 1
    obj = extract_json(r.content)
    if obj is None:
        print("the model's answer contained no parsable JSON mapping; try again with another model")
        return 1
    proposals, diag = parse_mappings(obj, tgt, "llm")
    print(f"{'(cached) ' if r.cached else ''}{diag['n_entries']} proposals parsed\n")

    vista = Vista(src, tgt, VistaConfig.v2())
    n = {"direct_wrong": 0, "vista_wrong": 0, "direct_ok": 0, "vista_ok": 0, "need": 0}
    print(f"{'target':34} {'LLM proposal':40} {'VISTA v2':16} note")
    for m in proposals:
        d = vista.decide(m)
        g = gold[m.target]
        direct = score_decision("ACCEPT" if m.source else "NO_MATCH", m.source, m.transform.to_dict(), g, rows)
        checked = score_decision(d.outcome, d.final_source, d.final_transform, g, rows)
        n["need"] += bool(g["sources"])
        n["direct_wrong"] += direct["silent_error"]; n["vista_wrong"] += checked["silent_error"]
        n["direct_ok"] += direct["correct"] and bool(g["sources"]); n["vista_ok"] += checked["correct"] and bool(g["sources"])
        prop = f"{m.source} {[o.get('op') for o in m.transform.to_dict().get('ops', [])] if m.source else ''}"
        if d.repair:
            note = f"{d.repair} repair -> {[o.get('op') + (' ' + str(o.get('from')) + '->' + str(o.get('to')) if o.get('op') == 'convert' else '') for o in (d.final_transform or {}).get('ops', [])]}"
        elif d.outcome == "ABSTAIN":
            note = "unmet evidence obligation: " + ", ".join(d.unmet_obligations)
        elif d.outcome == "REJECT":
            note = next((f"{k}: {d.reasons.get(k, '')}" for k, v in d.statuses.items() if v == "VIOL"), "rejected")
        else:
            note = ""
        print(f"{m.target[:34]:34} {prop[:40]:40} {d.outcome:16} {str(note)[:60]}")
    t = len(proposals)
    print(f"\n{'':22}{'wrong values written':>22}{'correct values (of ' + str(n['need']) + ' required)':>34}")
    print(f"{'LLM alone':22}{n['direct_wrong']:>22}{n['direct_ok']:>34}")
    print(f"{'LLM + VISTA v2':22}{n['vista_wrong']:>22}{n['vista_ok']:>34}")
    print(f"({t} targets; scored by executing each mapping on {len(rows or [])} sample rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
