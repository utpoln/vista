"""Regression tests for the correction round (tier T2 options). Defaults must keep T1 behaviour."""
import itertools
import os
import random

import numpy as np
import pytest

from vista.schema import Attribute, Schema, Mapping, Transform
from vista.units import parse_unit, convert_values, angle_convention_ambiguous, MTCONNECT_UNITS
from vista.validation.engine import Vista, VistaConfig


def conv(a, b, x, mode):
    old = os.environ.get("VISTA_UNIT_SEMANTICS")
    os.environ["VISTA_UNIT_SEMANTICS"] = mode
    try:
        return float(convert_values([x], parse_unit(a, "speed"), parse_unit(MTCONNECT_UNITS.get(b, b), "speed"))[0])
    finally:
        if old is None:
            os.environ.pop("VISTA_UNIT_SEMANTICS", None)
        else:
            os.environ["VISTA_UNIT_SEMANTICS"] = old


# --- unit semantics: independent reference values (ISO 80000-3 rotational frequency; NIST SP 811 B.8) ---
@pytest.mark.parametrize("a,b,x,expected", [
    ("1/min", "REVOLUTION/MINUTE", 60.0, 60.0),        # rotational frequency: 1/min == r/min
    ("Hz", "REVOLUTION/MINUTE", 60.0, 3600.0),         # 60 s^-1 rotational frequency = 3600 r/min
    ("1/s", "REVOLUTION/MINUTE", 1.0, 60.0),
    ("rpm", "REVOLUTION/MINUTE", 1500.0, 1500.0),
    ("rad/s", "REVOLUTION/MINUTE", 2 * np.pi, 60.0),  # angular velocity: 2*pi rad/s = 1 r/s = 60 r/min
    ("deg/s", "REVOLUTION/MINUTE", 360.0, 60.0),
])
def test_rotational_frequency_mode(a, b, x, expected):
    assert conv(a, b, x, "rotational_frequency") == pytest.approx(expected, rel=1e-9)


def test_default_pint_mode_unchanged():
    # frozen behaviour: Pint reads a bare 1/min as rad/min, giving the 1/(2*pi) factor
    assert conv("1/min", "REVOLUTION/MINUTE", 60.0, "pint") == pytest.approx(60.0 / (2 * np.pi))
    assert conv("rad/s", "REVOLUTION/MINUTE", 2 * np.pi, "pint") == pytest.approx(60.0)


def test_angle_ambiguity_detection():
    P = lambda u: parse_unit(u, "speed")
    assert angle_convention_ambiguous(P("1/min"), P("revolution/minute"))
    assert angle_convention_ambiguous(P("Hz"), P("revolution/minute"))
    assert not angle_convention_ambiguous(P("rad/s"), P("revolution/minute"))
    assert not angle_convention_ambiguous(P("1/s"), P("1/min"))
    assert not angle_convention_ambiguous(P("degC"), P("K"))


# --- engine fixtures ---
def _schemas():
    src = Schema("s", "source", "f", attributes=[
        Attribute(name="spindle_speed", description="spindle rotational speed", datatype="float", unit="1/min", sample_values=[1200.0, 1210.0]),
        Attribute(name="temp_a", description="bearing temperature", datatype="float", unit="degC", sample_values=[40.0, 41.0]),
        Attribute(name="temp_b", description="bearing temperature", datatype="float", unit="degC", sample_values=[39.0, 42.0]),
        Attribute(name="id_col", description="row number", datatype="integer", sample_values=[1, 2, 3]),
    ])
    tgt = Schema("t", "target", "mtc", attributes=[
        Attribute(name="Spindle/RotaryVelocity", datatype="float", unit="REVOLUTION/MINUTE", category="SAMPLE", type="ROTARY_VELOCITY", subtype="ACTUAL"),
        Attribute(name="Bearing/Temperature", datatype="float", unit="CELSIUS", category="SAMPLE", type="TEMPERATURE"),
        Attribute(name="Motor/Temperature", datatype="float", unit="CELSIUS", category="SAMPLE", type="TEMPERATURE"),
        Attribute(name="plain_column", datatype="integer"),
    ])
    return src, tgt


def test_angle_ambiguity_abstains():
    src, tgt = _schemas()
    m = Mapping("Spindle/RotaryVelocity", "spindle_speed", Transform.from_any({"op": "identity"}))
    d = Vista(src, tgt, VistaConfig(angle_ambiguity_abstain=True)).decide(m)
    assert d.outcome == "ABSTAIN" and "C3_conversion" in d.unmet_obligations


def test_gate_bypasses_only_unannotated_targets():
    src, tgt = _schemas()
    v = Vista(src, tgt, VistaConfig(applicability_gate=True))
    d = v.decide(Mapping("plain_column", "id_col", Transform()))
    assert d.outcome == "ACCEPT" and d.final_source == "id_col"
    assert v.decide(Mapping("plain_column", "ghost", Transform())).outcome == "REJECT"
    # annotated targets are still validated exactly as without the gate
    m = Mapping("Bearing/Temperature", "temp_a", Transform())
    assert v.decide(m).outcome == Vista(src, tgt, VistaConfig()).decide(m).outcome


def test_unknown_as_violation_never_abstains():
    src, tgt = _schemas()
    m = Mapping("Spindle/RotaryVelocity", "spindle_speed", Transform())
    d = Vista(src, tgt, VistaConfig(unknown_as_violation=True)).decide(m)
    assert d.outcome != "ABSTAIN"


def test_order_independent_mode_is_permutation_invariant():
    src, tgt = _schemas()
    # two hallucinated proposals compete for the same alternatives
    maps = [Mapping("Bearing/Temperature", "ghost1", Transform()), Mapping("Motor/Temperature", "ghost2", Transform()),
            Mapping("Spindle/RotaryVelocity", "spindle_speed", Transform()), Mapping("plain_column", None, Transform())]
    v = Vista(src, tgt, VistaConfig(order_independent=True))
    ref = {d.target: (d.outcome, d.final_source) for d in v.run(maps)}
    for perm in itertools.permutations(maps):
        assert {d.target: (d.outcome, d.final_source) for d in v.run(list(perm))} == ref


def test_default_config_unchanged_flags():
    c = VistaConfig()
    assert not (c.unknown_as_violation or c.applicability_gate or c.angle_ambiguity_abstain or c.order_independent)


# --- post-hoc parser corrections (run in a subprocess: the parser cache is per process) ---
def _profile_in_subprocess(desc, unit, fix):
    import json, subprocess, sys
    code = ("import json,sys;sys.path.insert(0,'src');from vista.metadata import extract_source_profile;"
            "from vista.schema import Attribute;"
            f"p=extract_source_profile(Attribute(name='x',description={desc!r},unit={unit!r},datatype='float',sample_values=[1.0,2.0]));"
            "print(json.dumps([p.unit.pint_expr if p.unit else None, p.pressure_ref]))")
    env = dict(os.environ, VISTA_PARSER_FIX="1" if fix else "0")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env,
                         cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return json.loads(out.stdout.strip().splitlines()[-1])


@pytest.mark.parametrize("desc,unit,expected", [
    ("evaporator pressure above ambient in kPa(g)", None, ["kPa", "gauge"]),
    ("heat sealer absolute pressure reading in bar(a)", None, ["bar", "absolute"]),
    ("motor current trace", "amps", ["ampere", None]),
])
def test_parser_fix(desc, unit, expected):
    assert _profile_in_subprocess(desc, unit, True) == expected


def test_parser_default_is_frozen_behaviour():
    # documents the frozen (T1) defect: '(g)' read as gram
    assert _profile_in_subprocess("evaporator pressure above ambient in kPa(g)", None, False)[0] == "g"
