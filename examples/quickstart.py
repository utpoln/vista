"""Validate three hand-written mappings for the AI4I 2020 schema against MTConnect targets."""
import os
os.environ.setdefault("VISTA_VERSION", "2")   # VISTA v2 unit parser (must be set before importing vista)
from pathlib import Path
from vista.schema import load_schema
from vista.schema import Mapping, Transform
from vista.validation.engine import Vista, VistaConfig

B = Path(__file__).resolve().parents[1] / "data/processed/dataset_b"
pair = __import__("json").loads((B / "B_ai4i.json").read_text())
from vista.schema import Schema
src, tgt = Schema.from_dict(pair["source"]), Schema.from_dict(pair["target"])
print("targets:", [t.name for t in tgt.attributes][:6])
t_temp = "Process/Temperature"
proposals = [
    Mapping(target=t_temp, source="Process temperature", transform=Transform.from_any({"op": "identity"})),   # unit error
    Mapping(target=t_temp, source="Process temperature", transform=Transform.from_any({"op": "convert", "from": "K", "to": "degC"})),
    Mapping(target=t_temp, source="Room temperature", transform=Transform.from_any({"op": "identity"})),          # hallucinated column
]
v = Vista(src, tgt, VistaConfig.v2())   # frozen VISTA v2 configuration
for m in proposals:
    d = v.decide(m)
    print(f"{m.source!r:28} {m.transform.ops} -> {d.outcome:16} "
          f"final={d.final_source} {d.final_transform} repair={d.repair}\n    statuses={d.statuses} reasons={d.reasons}")
