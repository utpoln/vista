"""Module A: typed semantic metadata extraction.

Every field is either a value derived from *explicit* evidence (documented unit,
description cue, information-model annotation, or observed instance values) or
``None`` meaning UNKNOWN. Each derived value records its evidence string.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from .schema import Attribute
from .units import ParsedUnit, parse_unit, unit_from_text, kind_cues

# --------------------------------------------------------------------------------------
# Target-side knowledge of the information model (MTConnect). These are facts of the
# standard (definitions in MTConnectDevices_2.7.xsd), not dataset labels.
MTC_PRESSURE_REF = {"PRESSURE": "gauge", "PRESSURE_ABSOLUTE": "absolute"}
MTC_IDENTIFIERS = {
    "PART_UNIQUE_ID": ("part", "unique"), "SERIAL_NUMBER": ("part", "unique"), "PART_ID": ("part", None),
    "PART_KIND_ID": ("part_class", None), "DEVICE_UUID": ("device", "global"), "UUID": ("any", "global"),
    "PROCESS_OCCURRENCE_ID": ("process", None), "PROCESS_AGGREGATE_ID": ("process", None),
    "OPERATOR_ID": ("operator", None), "TOOL_ASSET_ID": ("tool", "unique"), "TOOL_NUMBER": ("tool", "local"),
    "FIXTURE_ID": ("fixture", None), "LOT": ("lot", None), "ASSET_ID": ("asset", "unique"),
}
MTC_STAT = {"AVERAGE": "mean", "MAXIMUM": "max", "MINIMUM": "min", "MEDIAN": "median",
            "ROOT_MEAN_SQUARE": "rms", "STANDARD_DEVIATION": "std", "RANGE": "range", "MODE": "mode",
            "KURTOSIS": "kurtosis"}
MTC_COUNT_TYPES = {"PART_COUNT", "CYCLE_COUNT", "LOAD_COUNT"}


@dataclass
class Profile:
    name: str
    role: Optional[str] = None            # quantity | identifier | timestamp | state | count | text
    dtype: Optional[str] = None           # numeric | string | timestamp | boolean
    unit: Optional[ParsedUnit] = None
    unit_raw: Optional[str] = None
    kinds: set = field(default_factory=set)
    pressure_ref: Optional[str] = None    # absolute | gauge | differential | vacuum | non_absolute
    aggregation: Optional[str] = None     # instantaneous | mean | max | min | sum | std | rms | median
    id_entity: Optional[str] = None
    id_scope: Optional[str] = None        # global | unique | local
    temporal: Optional[str] = None        # event_time | processing_time | time_of_day | cycle_index | duration
    cardinality: Optional[str] = None     # scalar | array
    array_len: Optional[int] = None
    domain: Optional[tuple] = None        # (lo, hi) admissible numeric range in the attribute's unit
    setpoint: Optional[str] = None        # actual | commanded
    evidence: dict = field(default_factory=dict)


def _text(a: Attribute) -> str:
    return " ".join(x for x in [a.name, a.description or ""] if x)


def _dtype(a: Attribute) -> Optional[str]:
    d = (a.datatype or "").lower()
    if d in {"float", "double", "decimal", "real", "number", "numeric", "continuous", "integer", "int", "long"}:
        return "numeric"
    if d in {"string", "str", "text", "categorical", "varchar", "char"}:
        return "string"
    if d in {"timestamp", "datetime", "date", "time", "date-time"}:
        return "timestamp"
    if d in {"bool", "boolean", "binary"}:
        return "boolean"
    return None


def _flat_samples(a: Attribute) -> list:
    out = []
    for v in a.sample_values or []:
        if isinstance(v, (list, tuple)):
            out.extend(v)
        else:
            out.append(v)
    return out


def _numeric_samples(a: Attribute) -> Optional[np.ndarray]:
    vals = []
    for v in _flat_samples(a):
        try:
            if isinstance(v, bool):
                return None
            vals.append(float(v))
        except (TypeError, ValueError):
            return None
    return np.asarray(vals) if vals else None


_AGG_PATTERNS = [
    ("mean", r"\b(average[sd]?|averaged|mean|avg)\b"),
    ("max", r"\b(maximum|max|peak)\b"),
    ("min", r"\b(minimum)\b|(^|_)min_|_min$"),
    ("std", r"\b(standard deviation|stdev|std\.?\s?dev|std)\b"),
    ("rms", r"\b(rms|root mean square)\b"),
    ("sum", r"\b(total over|summed|sum of|cumulative|accumulated)\b"),
    ("instantaneous", r"\b(instantaneous|instant value|snapshot|actual value|raw value|spot value)\b"),
]


def _unit_from_phrase(desc: str, context: str) -> Optional[str]:
    """Unit stated as a trailing phrase, e.g. '... in kPa abs' or '... expressed in degrees Fahrenheit'."""
    m = re.search(r"\b(?:in|expressed in|unit[s]?:?)\s+((?:degrees?\s+)?[^\s,;]+(?:\s?\([ag]\)|\s(?:abs|RH|r\.h\.))?)\s*$", desc.strip())
    if not m:
        return None
    cand = m.group(1)
    return cand if parse_unit(cand, context) is not None else None


def extract_source_profile(a: Attribute, schema_context: str = "") -> Profile:
    t = _text(a)
    tl = t.lower()
    p = Profile(name=a.name)
    p.kinds = kind_cues(t)
    p.dtype = _dtype(a)
    nums = _numeric_samples(a)
    if p.dtype is None:
        if nums is not None:
            p.dtype = "numeric"; p.evidence["dtype"] = "inferred from sample values"
        elif a.sample_values:
            p.dtype = "string"; p.evidence["dtype"] = "inferred from sample values"

    # unit: documented field first, then a bracketed unit embedded in the name/description
    raw = a.unit if a.unit not in (None, "") else (unit_from_text(a.name) or unit_from_text(a.description or "")
                                                   or _unit_from_phrase(a.description or "", t))
    if raw:
        p.unit_raw = raw
        p.unit = parse_unit(raw, t)
        p.evidence["unit"] = f"documented unit {raw!r} -> {p.unit.pint_expr if p.unit else 'UNRESOLVED'}"

    # cardinality
    st = (a.structure or "").lower()
    m = re.search(r"array\[(\d+)\]", st)
    if m:
        p.cardinality, p.array_len = "array", int(m.group(1)); p.evidence["cardinality"] = a.structure
    elif st == "scalar":
        p.cardinality = "scalar"
    elif a.sample_values:
        if any(isinstance(v, (list, tuple)) for v in a.sample_values):
            p.cardinality = "array"; p.evidence["cardinality"] = "list-valued samples"
        else:
            p.cardinality = "scalar"

    # aggregation
    # aggregation cues; sentences that describe how values were *generated or distributed*
    # (e.g. "normalized to a standard deviation of 2 K") are not statements about aggregation
    agg_text = " ".join(x for x in re.split(r"(?<=[.;])\s+|,\s+", tl)
                        if not re.search(r"generat|distribut|normali[sz]|noise|random", x))
    for agg, pat in _AGG_PATTERNS:
        if re.search(pat, agg_text):
            p.aggregation = agg; p.evidence["aggregation"] = f"text cue /{pat}/"; break
    if p.aggregation is None and schema_context and p.dtype == "numeric":
        # schema-level documentation that applies to all measured variables, e.g.
        # "Features consist of hourly average ambient variables"
        sc = schema_context.lower()
        if re.search(r"(hourly|daily|minute|per[- ]cycle)?\s*(average[sd]?|averaged|mean)\b", sc) and \
                not re.search(r"average or sum|average and sum|sum or average", sc):
            p.aggregation = "mean"; p.evidence["aggregation"] = "schema-level documentation: averaged variables"

    # actual vs commanded (setpoint) semantics
    if re.search(r"\b(demand(ed)?|command(ed)?|set ?point|set-point|target value|reference value|requested)\b", tl):
        p.setpoint = "commanded"; p.evidence["setpoint"] = "text cue: commanded/demanded"
    elif re.search(r"\b(actual|measured|physical)\b", tl):
        p.setpoint = "actual"; p.evidence["setpoint"] = "text cue: actual/measured"

    # pressure reference
    if p.unit and p.unit.pressure_ref:
        p.pressure_ref = p.unit.pressure_ref; p.evidence["pressure_ref"] = f"unit {p.unit_raw}"
    elif re.search(r"\b(differential|difference|drop|delta)\b|\bdp\b", tl):
        p.pressure_ref = "differential"; p.evidence["pressure_ref"] = "text cue: differential"
    elif re.search(r"\bvacuum\b", tl):
        p.pressure_ref = "vacuum"; p.evidence["pressure_ref"] = "text cue: vacuum"
    elif re.search(r"\babsolute\b|relative to (a )?vacuum|\b(ambient|atmospheric|barometric) (air )?pressure\b", tl):
        p.pressure_ref = "absolute"; p.evidence["pressure_ref"] = "text cue: absolute/ambient"
    elif re.search(r"\bgauge\b|\bgage\b|relative to atmospher", tl):
        p.pressure_ref = "gauge"; p.evidence["pressure_ref"] = "text cue: gauge"
    if p.pressure_ref is None and nums is not None and p.unit is not None and \
            p.unit.dimensionality == parse_unit("Pa").dimensionality and np.nanmin(nums) < 0:
        p.pressure_ref = "non_absolute"; p.evidence["pressure_ref"] = "negative pressure values observed"

    # temporal semantics
    is_time_word = re.search(r"time ?stamp|\btime\b|\bdate\b|datetime|\bts\b|_at\b|midnight|cycle", tl)
    # a documented non-time physical unit means the attribute is a measured quantity, whatever
    # its description says about record structure (e.g. "one row per 60 s load cycle")
    nontime_unit = p.unit is not None and p.unit.dimensionality != parse_unit("s").dimensionality
    if (p.dtype == "timestamp" or is_time_word) and not nontime_unit:
        if re.search(r"process(ing|ed)|ingest|receiv|insert|load(ed)? (time|date)|export|etl|arriv|creat(ed|ion)|logged by|server", tl):
            p.temporal = "processing_time"
        elif re.search(r"midnight|time of day|seconds from|hour of day", tl):
            p.temporal = "time_of_day"
        elif re.search(r"in cycles|cycle number|cycle index|\bcycles?\b", tl) and p.dtype != "timestamp":
            p.temporal = "cycle_index"
        elif re.search(r"measur|sampl|acqui|observ|event|occurr|collected|captured|reading|recorded at", tl):
            p.temporal = "event_time"
        elif re.search(r"duration|elapsed|wear|runtime|run time|operating (time|hours)", tl):
            p.temporal = "duration"
        if p.temporal:
            p.evidence["temporal"] = f"text cue -> {p.temporal}"

    # identifier semantics
    is_id = re.search(r"\bid\b|_id\b|\bid$|identifier|uuid|guid|serial|\bindex\b|\buid\b|\budi\b|unit number|\bno\.", tl)
    if is_id:
        if re.search(r"uuid|guid|globally unique|universally unique", tl):
            p.id_scope = "global"
        elif re.search(r"serial number|serial no|serial", tl):
            p.id_scope = "unique"
        elif re.search(r"\bindex\b|\brow\b|ranging from|sequence|running number|local|surrogate|unique identifier ranging", tl):
            p.id_scope = "local"
        if p.id_scope is None and nums is not None and len(nums) >= 3 and np.all(np.diff(nums) == 1):
            p.id_scope = "local"; p.evidence["id_scope"] = "consecutive integer values (surrogate key)"
        for ent, pat in [("part", r"\bpart|product|workpiece|piece\b"), ("device", r"machine|device|equipment|engine|\bunit\b|asset|turbine|compressor"),
                         ("process", r"process|operation|\bjob\b|order|batch"), ("operator", r"operator|user|employee"),
                         ("tool", r"\btool\b"), ("record", r"\brow\b|record|sample|observation|data point|\bindex\b|\buid\b|\budi\b")]:
            if re.search(pat, tl):
                p.id_entity = ent; break
        p.evidence["identifier"] = f"entity={p.id_entity} scope={p.id_scope}"

    # role
    if is_id and p.unit is None and (p.dtype in (None, "string", "numeric")):
        p.role = "identifier"
    elif p.dtype == "timestamp" or p.temporal in ("event_time", "processing_time", "time_of_day", "cycle_index"):
        p.role = "timestamp"
    elif p.unit is not None or p.unit_raw:
        p.role = "quantity"
    elif nums is not None and set(np.unique(nums)).issubset({0.0, 1.0}):
        p.role = "state"
    elif p.dtype == "numeric":
        p.role = "quantity"
    elif p.dtype == "string":
        p.role = "text"

    # physical domain of the attribute in its own unit (absolute temperature / absolute pressure >= 0)
    if p.unit is not None:
        dim = p.unit.dimensionality
        if p.unit.pint_expr in ("kelvin", "degR"):
            p.domain = (0.0, None)
    return p


def extract_target_profile(a: Attribute) -> Profile:
    """Profile of an information-model element (MTConnect DataItem or observation attribute)."""
    t = _text(a)
    p = Profile(name=a.name)
    p.kinds = kind_cues(t)
    typ = (a.type or "").upper()
    cat = (a.category or "").upper()
    if a.unit:
        p.unit_raw = a.unit
        p.unit = parse_unit(a.unit, t)
    sub = (a.subtype or "").upper()
    if sub in ("ACTUAL",):
        p.setpoint = "actual"
    elif sub in ("COMMANDED", "PROGRAMMED", "TARGET", "SET_POINT"):
        p.setpoint = "commanded"
    if cat == "SAMPLE":
        p.role, p.dtype = "quantity", "numeric"
        p.aggregation = MTC_STAT.get((a.statistic or "").upper(), "instantaneous")
        p.evidence["aggregation"] = f"statistic={a.statistic or 'none (reported value)'}"
        p.cardinality = "scalar"
        if typ in MTC_PRESSURE_REF:
            p.pressure_ref = MTC_PRESSURE_REF[typ]; p.evidence["pressure_ref"] = f"MTConnect {typ} definition"
        if p.unit is not None and p.unit.pint_expr == "percent":
            p.domain = (0.0, 100.0)
        if typ == "PRESSURE_ABSOLUTE":
            p.domain = (0.0, None)
    elif typ in MTC_IDENTIFIERS:
        p.role, p.dtype = "identifier", "string"
        p.id_entity, p.id_scope = MTC_IDENTIFIERS[typ]
        p.cardinality = "scalar"
    elif typ in MTC_COUNT_TYPES:
        p.role, p.dtype, p.cardinality = "count", "numeric", "scalar"
    elif typ in ("TIMESTAMP", "OBSERVATION_TIMESTAMP"):
        p.role, p.dtype, p.temporal, p.cardinality = "timestamp", "timestamp", "event_time", "scalar"
        p.evidence["temporal"] = "MTConnect observation timestamp (event time)"
    elif cat == "EVENT":
        p.role, p.dtype, p.cardinality = "state", "string", "scalar"
    elif not cat and not typ:
        # D12 (post-hoc fix): a target without information-model annotations (e.g. a relational column)
        # is profiled from its own documentation exactly like a source element.
        return extract_source_profile(a)
    else:
        p.role = None
    return p
