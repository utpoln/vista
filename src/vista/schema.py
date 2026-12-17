"""Schema, attribute, transformation and mapping representations.

All metadata fields are optional; a missing field is represented by ``None``
and is never interpreted as evidence of compatibility.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Optional


@dataclass
class Attribute:
    """A schema element as it is *visible* to every method (no hidden labels)."""
    name: str
    description: Optional[str] = None
    datatype: Optional[str] = None          # e.g. float, integer, string, timestamp, boolean
    unit: Optional[str] = None              # raw unit string exactly as documented
    structure: Optional[str] = None         # e.g. "scalar", "array[60]"
    sample_values: list = field(default_factory=list)
    # Target-side (information-model) annotations, present only when the model defines them
    category: Optional[str] = None          # MTConnect: SAMPLE / EVENT / CONDITION
    type: Optional[str] = None              # MTConnect DataItem type, e.g. TEMPERATURE
    subtype: Optional[str] = None
    statistic: Optional[str] = None         # MTConnect statistic, e.g. AVERAGE
    extra: dict = field(default_factory=dict)

    def visible_dict(self, max_samples: int = 5) -> dict:
        d = {k: v for k, v in asdict(self).items() if v not in (None, [], {}, "")}
        if "sample_values" in d:
            d["sample_values"] = d["sample_values"][:max_samples]
        d.pop("extra", None)
        return d


@dataclass
class Schema:
    schema_id: str
    role: str                                # "source" or "target"
    family: str
    description: Optional[str] = None
    attributes: list[Attribute] = field(default_factory=list)

    def get(self, name: str) -> Optional[Attribute]:
        for a in self.attributes:
            if a.name == name:
                return a
        return None

    def names(self) -> list[str]:
        return [a.name for a in self.attributes]

    @staticmethod
    def from_dict(d: dict) -> "Schema":
        attrs = [Attribute(**a) for a in d.get("attributes", [])]
        return Schema(d["schema_id"], d["role"], d["family"], d.get("description"), attrs)

    def to_dict(self) -> dict:
        return {"schema_id": self.schema_id, "role": self.role, "family": self.family,
                "description": self.description, "attributes": [asdict(a) for a in self.attributes]}


@dataclass
class Transform:
    """Restricted transformation DSL. Never executes arbitrary code.

    ops (applied in order):
      {"op": "identity"}
      {"op": "reduce", "fn": "mean"|"max"|"min"|"sum"|"last"|"first"}   (array -> scalar)
      {"op": "linear", "scale": a, "offset": b}                          (y = a*x + b)
      {"op": "convert", "from": "<unit>", "to": "<unit>"}                (unit conversion)
      {"op": "cast", "to": "string"|"integer"|"float"}
    """
    ops: list[dict] = field(default_factory=lambda: [{"op": "identity"}])

    def to_dict(self) -> dict:
        return {"ops": self.ops}

    @staticmethod
    def from_any(x: Any) -> "Transform":
        if x is None:
            return Transform([{"op": "identity"}])
        if isinstance(x, Transform):
            return x
        def clean(ops):
            # non-dict entries are kept as an explicit malformed marker so validation can reject them
            return [o if isinstance(o, dict) else {"op": "__malformed__", "raw": str(o)[:80]} for o in ops]
        if isinstance(x, dict) and "ops" in x:
            ops = x["ops"] if isinstance(x["ops"], list) else [x["ops"]]
            return Transform(clean(ops) or [{"op": "identity"}])
        if isinstance(x, dict) and "op" in x:
            return Transform([x])
        if isinstance(x, list):
            return Transform(clean(x) or [{"op": "identity"}])
        if isinstance(x, str) and x.strip().lower() in ("identity", "none", ""):
            return Transform([{"op": "identity"}])
        return Transform([{"op": "__malformed__", "raw": str(x)[:80]}])


@dataclass
class Mapping:
    """A proposed correspondence for one target attribute (``source=None`` means no match)."""
    target: str
    source: Optional[str]
    transform: Transform = field(default_factory=Transform)
    confidence: Optional[float] = None
    alternatives: list[str] = field(default_factory=list)
    origin: str = ""                         # which method proposed it

    def to_dict(self) -> dict:
        return {"target": self.target, "source": self.source, "transform": self.transform.to_dict(),
                "confidence": self.confidence, "alternatives": self.alternatives, "origin": self.origin}


def load_schema(path: str | Path) -> Schema:
    return Schema.from_dict(json.loads(Path(path).read_text()))
