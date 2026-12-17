import json
import math

import pytest

from vista.schema import Attribute, Schema, Mapping, Transform
from vista.units import parse_unit, convert_values, linear_coefficients
from vista.transform import apply_transform, validate_transform, TransformError
from vista.metadata import extract_source_profile, extract_target_profile
from vista.validation.constraints import (c2_dimension, c3_conversion, c4_pressure_ref, c5_aggregation, c6_identifier,
                                          c7_temporal, c8_cardinality, c10_setpoint, SAT, VIOL, UNK, NA)
from vista.validation.engine import Vista, VistaConfig, ACCEPT, ACCEPT_REPAIRED, REJECT, ABSTAIN, NO_MATCH
from vista.evaluation.metrics import score_decision, gold_transform, downstream_cells


def T(**k):
    return Attribute(**k)


# ---------------------------------------------------------------- units
def test_ambiguous_symbols_need_context():
    assert parse_unit("C", "Ambient temperature").pint_expr == "degC"
    assert parse_unit("C", "") is None
    assert parse_unit("Nm", "Torque").pint_expr == "N*m"
    assert parse_unit("Nm", "") is None
    assert parse_unit("F", "capacitor capacitance").pint_expr == "farad"


def test_pressure_reference_units():
    assert parse_unit("psia").pressure_ref == "absolute"
    assert parse_unit("psig").pressure_ref == "gauge"
    assert parse_unit("bar").pressure_ref is None


def test_offset_conversion_and_coefficients():
    k, c = parse_unit("K"), parse_unit("CELSIUS")
    assert math.isclose(convert_values([273.15], k, c)[0], 0.0, abs_tol=1e-9)
    s, o = linear_coefficients(parse_unit("°F", "temperature"), c)
    assert math.isclose(s, 5 / 9, rel_tol=1e-9) and math.isclose(o, -32 * 5 / 9, rel_tol=1e-9)
    assert math.isclose(convert_values([1], parse_unit("°R", "temperature"), c)[0], (1 - 491.67) * 5 / 9, rel_tol=1e-9)


def test_unparseable_unit_is_unknown():
    assert parse_unit("milibar") is None
    assert parse_unit("0C", "oil temperature") is None


# ---------------------------------------------------------------- transform DSL
def test_dsl_executes_and_rejects_unknown_ops():
    t = Transform([{"op": "reduce", "fn": "mean"}, {"op": "linear", "scale": 2, "offset": 1}])
    assert apply_transform(t, [1, 3]) == 5.0
    assert validate_transform(Transform([{"op": "python", "code": "import os"}])) is not None
    with pytest.raises(TransformError):
        apply_transform(Transform([{"op": "reduce", "fn": "mean"}]), 3.0)


# ---------------------------------------------------------------- metadata
def test_generation_sentences_are_not_aggregation():
    p = extract_source_profile(T(name="Air temperature", unit="K", datatype="float",
                                 description="generated using a random walk process later normalized to a standard deviation of 2 K"))
    assert p.aggregation is None


def test_cycle_structure_is_not_temporal_for_quantities():
    p = extract_source_profile(T(name="TS1", unit="°C", datatype="float", structure="array[60]",
                                 description="Temperature; one row per 60 s load cycle"))
    assert p.temporal is None and p.role == "quantity" and p.cardinality == "array"


def test_schema_level_average():
    p = extract_source_profile(T(name="AT", unit="C", datatype="float", description="Temperature (T)"),
                               "Features consist of hourly average ambient variables")
    assert p.aggregation == "mean"


def test_negative_pressure_excludes_absolute():
    p = extract_source_profile(T(name="TP2", unit="bar", datatype="float", description="pressure", sample_values=[-0.01, 9.3]))
    assert p.pressure_ref == "non_absolute"


# ---------------------------------------------------------------- constraints (three-valued)
TGT_TEMP = T(name="t", category="SAMPLE", type="TEMPERATURE", unit="CELSIUS")
TGT_PABS = T(name="pa", category="SAMPLE", type="PRESSURE_ABSOLUTE", unit="PASCAL")


def test_dimension_three_valued():
    tp = extract_target_profile(TGT_TEMP)
    assert c2_dimension(extract_source_profile(T(name="x", unit="K", datatype="float")), tp, Transform())[0] == SAT
    assert c2_dimension(extract_source_profile(T(name="x", unit="bar", datatype="float")), tp, Transform())[0] == VIOL
    assert c2_dimension(extract_source_profile(T(name="x", datatype="float")), tp, Transform())[0] == UNK


def test_conversion_check_detects_missing_offset():
    src = T(name="x", unit="K", datatype="float", sample_values=[300.0])
    sp, tp = extract_source_profile(src), extract_target_profile(TGT_TEMP)
    assert c3_conversion(sp, tp, Transform(), src)[0] == VIOL
    assert c3_conversion(sp, tp, Transform([{"op": "linear", "scale": 1, "offset": -273.15}]), src)[0] == SAT


def test_pressure_ref():
    tp = extract_target_profile(TGT_PABS)
    assert c4_pressure_ref(extract_source_profile(T(name="P2", unit="psia")), tp, Transform())[0] == SAT
    assert c4_pressure_ref(extract_source_profile(T(name="p", unit="psig")), tp, Transform())[0] == VIOL
    assert c4_pressure_ref(extract_source_profile(T(name="p", unit="bar")), tp, Transform())[0] == UNK


def test_identifier_scope_and_entity():
    tp = extract_target_profile(T(name="u", category="EVENT", type="PART_UNIQUE_ID"))
    loc = extract_source_profile(T(name="part_seq", datatype="integer", description="running number of the part", sample_values=[1, 2, 3]))
    ser = extract_source_profile(T(name="part_serial", datatype="string", description="serial number of the part"))
    assert c6_identifier(loc, tp, Transform())[0] == VIOL
    assert c6_identifier(ser, tp, Transform())[0] == SAT


def test_temporal_role():
    tp = extract_target_profile(T(name="ts", category="OBSERVATION_ATTRIBUTE", type="TIMESTAMP", datatype="timestamp"))
    ev = extract_source_profile(T(name="ts", datatype="timestamp", description="time the measurement was taken"))
    pr = extract_source_profile(T(name="load_ts", datatype="timestamp", description="time the record was inserted into the database"))
    un = extract_source_profile(T(name="timestamp", datatype="timestamp", description="date time"))
    assert c7_temporal(ev, tp, Transform())[0] == SAT
    assert c7_temporal(pr, tp, Transform())[0] == VIOL
    assert c7_temporal(un, tp, Transform())[0] == UNK


def test_cardinality_and_aggregation():
    tp = extract_target_profile(T(name="w", category="SAMPLE", type="WATTAGE", unit="WATT", statistic="AVERAGE"))
    sp = extract_source_profile(T(name="EPS1", unit="W", datatype="float", structure="array[6000]"))
    assert c8_cardinality(sp, tp, Transform())[0] == VIOL
    tr = Transform([{"op": "reduce", "fn": "mean"}])
    assert c8_cardinality(sp, tp, tr)[0] == SAT and c5_aggregation(sp, tp, tr)[0] == SAT
    assert c5_aggregation(sp, tp, Transform([{"op": "reduce", "fn": "max"}]))[0] == VIOL


def test_setpoint():
    tp = extract_target_profile(T(name="n", category="SAMPLE", type="ROTARY_VELOCITY", unit="REVOLUTION/MINUTE", subtype="ACTUAL"))
    assert c10_setpoint(extract_source_profile(T(name="Nf_dmd", unit="rpm", description="Demanded fan speed")), tp, Transform())[0] == VIOL
    assert c10_setpoint(extract_source_profile(T(name="Nf", unit="rpm", description="Physical fan speed")), tp, Transform())[0] == SAT


# ---------------------------------------------------------------- engine
def _pair():
    src = Schema("s", "source", "f", attributes=[
        T(name="Air temperature", unit="K", datatype="float", sample_values=[298.1]),
        T(name="P2", unit="psia", datatype="float", description="Pressure at fan inlet", sample_values=[14.62]),
        T(name="TP2", unit="bar", datatype="float", description="pressure on the compressor", sample_values=[-0.01, 9.0]),
        T(name="pres", datatype="float", description="pressure", sample_values=[3.0])])
    tgt = Schema("t", "target", "f", attributes=[TGT_TEMP, TGT_PABS,
                                                  T(name="pg", category="SAMPLE", type="PRESSURE", unit="PASCAL")])
    return src, tgt


def test_engine_outcomes():
    src, tgt = _pair()
    v = Vista(src, tgt)
    assert v.decide(Mapping("t", "Air temperature")).outcome == ACCEPT_REPAIRED
    assert v.decide(Mapping("t", "Air temperature", Transform([{"op": "convert", "from": "K", "to": "degC"}]))).outcome == ACCEPT
    assert v.decide(Mapping("t", None)).outcome == NO_MATCH
    d = v.decide(Mapping("pa", "TP2"), used_sources={"P2"})
    assert d.outcome == REJECT
    assert v.decide(Mapping("pg", "pres")).outcome == ABSTAIN
    assert v.decide(Mapping("t", "hallucinated_col")).outcome in (REJECT, ACCEPT_REPAIRED)


def test_closed_world_never_abstains():
    src, tgt = _pair()
    v = Vista(src, tgt, VistaConfig(closed_world=True))
    assert v.decide(Mapping("pg", "pres")).outcome == ACCEPT


def test_no_gauge_absolute_repair():
    src, tgt = _pair()
    v = Vista(src, tgt, VistaConfig(repair_alternative=False))
    assert v.decide(Mapping("pg", "P2")).outcome == REJECT


# ---------------------------------------------------------------- metrics
def test_scoring_and_downstream():
    g = {"sources": ["a"], "src_unit": "kelvin", "reduce": None, "ops": None, "target_unit": "CELSIUS", "status": "documented", "tags": []}
    inst = [{"a": 300.0}, {"a": 310.0}]
    ok = score_decision("ACCEPT", "a", {"ops": [{"op": "linear", "scale": 1, "offset": -273.15}]}, g, inst)
    bad = score_decision("ACCEPT", "a", {"ops": [{"op": "identity"}]}, g, inst)
    ab = score_decision("ABSTAIN", None, None, g, inst)
    assert ok["correct"] and not ok["silent_error"]
    assert bad["corr_ok"] and not bad["correct"] and bad["silent_error"]
    assert not ab["committed"] and not ab["silent_error"]
    dc = downstream_cells("ACCEPT", "a", {"ops": [{"op": "identity"}]}, g, inst)
    assert dc["cells_wrong"] == 2 and dc["cells_emitted"] == 2
    nm = {"sources": [], "src_unit": None, "reduce": None, "ops": None, "target_unit": None, "status": "documented", "tags": []}
    assert score_decision("NO_MATCH", None, None, nm, inst)["correct"]
    assert score_decision("ACCEPT", "a", None, nm, inst)["silent_error"]


def test_generic_target_profiled_from_documentation():
    """D12: relational targets without MTConnect annotations get a datatype (C1 decidable)."""
    from vista.schema import Attribute
    from vista.metadata import extract_target_profile
    from vista.validation.constraints import c1_type
    from vista.metadata import extract_source_profile
    from vista.schema import Transform
    t = Attribute(name="assay_type", datatype="string", sample_values=["B", "F"])
    s = Attribute(name="assay_category", datatype="string", sample_values=["B", "A"])
    tp, sp = extract_target_profile(t), extract_source_profile(s)
    assert tp.dtype == "string"
    assert c1_type(sp, tp, Transform())[0] == "SAT"
