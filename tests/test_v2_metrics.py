"""Regression tests for the final validation round: metric identities (decomposition), VISTA v2 parsing and
configuration, obligation policy. v1 defaults must stay unchanged."""
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from vista.evaluation.decomposition import (DECISION_CATS, CELL_CATS, decision_categories, cell_categories, summary,
                                            break_even_ratio, no_output_rows, rescore_no_output)
from vista.evaluation.metrics import score_decision, downstream_cells
from vista.validation.engine import VistaConfig

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- metric identities on constructed decisions
def _case(outcome, src, tr, gold_sources, rows=4):
    g = {"sources": gold_sources, "status": "documented", "tags": [], "src_unit": "degF" if gold_sources else None,
         "target_unit": "CELSIUS" if gold_sources else None}
    inst = [{"a": 32.0 + 9 * i, "b": float(i)} for i in range(rows)]
    sc = score_decision(outcome, src, tr, g, inst)
    dc = downstream_cells(outcome, src, tr, g, inst)
    return {"pair_id": "p", "method": "m", "model": "x", "outcome": outcome, **sc, **dc}


CONV = {"op": "convert", "from": "degF", "to": "degC"}
CASES = pd.DataFrame([
    _case("ACCEPT", "a", CONV, ["a"]),                     # correct write
    _case("ACCEPT", "a", {"op": "identity"}, ["a"]),       # wrong transformation, required target
    _case("ACCEPT", "b", CONV, ["a"]),                     # wrong source, required target
    _case("ACCEPT", "a", CONV, []),                        # spurious write
    _case("ABSTAIN", None, None, ["a"]),                   # missing (abstain)
    _case("REJECT", None, None, ["a"]),                    # missing (reject)
    _case("NO_MATCH", None, None, []),                     # correctly withheld
    _case("ABSTAIN", None, None, []),                      # withheld, but abstention is not "correct"
])


def test_decision_partition_is_exclusive_and_exhaustive():
    dc = decision_categories(CASES)
    assert (dc[DECISION_CATS].sum(axis=1) == 1).all()
    assert dc.sum().to_dict() == {"correct_write": 1, "wrong_required": 2, "spurious_write": 1,
                                  "missing_required": 2, "withheld_ok": 2}


def test_cell_partition_identities():
    cc = cell_categories(CASES)
    assert (cc[CELL_CATS].sum(axis=1) == cc.cell_total).all()           # every target cell in exactly one category
    req = CASES.gold_has_match
    lhs = cc.cell_correct + cc.cell_wrong_required + cc.cell_missing
    assert (lhs[req] == cc.cell_expected[req]).all()                     # expected cells: correct + wrong + missing
    assert (cc.cell_spurious[~req] == CASES.cells_wrong[~req]).all()     # spurious cells lie outside expected cells
    s = summary(CASES)
    assert s["cell_correct_per_expected"] + s["cell_wrong_required_per_expected"] + s["cell_missing_per_expected"] == pytest.approx(1)
    assert sum(s[f"{c}_per_total"] for c in CELL_CATS) == pytest.approx(1)


def test_selective_risk_and_silent_rate_definitions():
    s = summary(CASES)
    assert s["silent_error_rate"] == pytest.approx(3 / 8)       # wrong + spurious / decisions
    assert s["selective_risk"] == pytest.approx(3 / 4)          # wrong + spurious / written values
    assert s["value_coverage"] == pytest.approx(4 / 8)
    assert s["value_completeness"] == pytest.approx(1 / 5)      # correct writes / required decisions
    assert s["accuracy"] == pytest.approx(2 / 8)                # correct write + correct no-match


def test_cost_terms_do_not_overlap():
    dc = decision_categories(CASES)
    wrong = dc.wrong_required | dc.spurious_write
    assert not (wrong & dc.missing_required).any()


def test_break_even_ratio():
    # A: 1% wrong, 30% missing; B: 4% wrong, 9% missing -> equal cost at r = 0.21/0.03 = 7
    assert break_even_ratio(0.01, 0.30, 0.04, 0.09) == pytest.approx(7.0)
    assert break_even_ratio(0.01, 0.05, 0.04, 0.09) == 0.0           # A dominates
    assert break_even_ratio(0.05, 0.30, 0.04, 0.09) == float("inf")  # A never pays off


def test_no_output_rescoring():
    d = pd.DataFrame({"pair_id": ["p", "p", "q"], "model": ["m", "m", "m"], "method": ["llm", "llm+vista", "llm"],
                      "correct": [True, True, True]})
    f = pd.DataFrame({"pair_id": ["p"], "model": ["m"], "stage": ["map"], "status": ["missing"], "repeat": [0]})
    assert no_output_rows(d, f).tolist() == [True, True, False]
    assert rescore_no_output(d, f).tolist() == [False, False, True]


@pytest.mark.skipif(not (ROOT / "experiments/processed_outputs/posthoc_pint.csv").exists(), reason="decision file not present")
def test_identities_hold_on_evaluated_decisions():
    d = pd.read_csv(ROOT / "experiments/processed_outputs/posthoc_pint.csv", low_memory=False)
    d = d[d.dataset.isin(["B", "C"])]
    dc = decision_categories(d)
    assert (dc.sum(axis=1) == 1).all()
    cc = cell_categories(d)
    assert (cc[CELL_CATS].sum(axis=1) == cc.cell_total).all()
    req = d.gold_has_match.astype(str).eq("True")
    assert ((cc.cell_correct + cc.cell_wrong_required + cc.cell_missing)[req] == cc.cell_expected[req]).all()
    E, C = d.emitted.astype(str).eq("True"), d.correct.astype(str).eq("True")
    assert (d.silent_error.astype(str).eq("True") == (E & ~C)).all()


# ---------------------------------------------------------------- VISTA v2
def _profile(desc, unit, version):
    code = ("import json,sys;sys.path.insert(0,'src');from vista.metadata import extract_source_profile;"
            "from vista.schema import Attribute;"
            f"p=extract_source_profile(Attribute(name='x',description={desc!r},unit={unit!r},datatype='float',sample_values=[1.0,2.0]));"
            "print(json.dumps([p.unit.pint_expr if p.unit else None, p.pressure_ref]))")
    env = {k: v for k, v in os.environ.items() if k not in ("VISTA_PARSER_FIX", "VISTA_VERSION")}
    env["VISTA_VERSION"] = str(version)
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, cwd=ROOT)
    return json.loads(out.stdout.strip().splitlines()[-1])


@pytest.mark.parametrize("desc,unit,v2", [
    ("line pressure kPa(g)", None, ["kPa", "gauge"]),          # reference read from the suffix, no text cue needed
    ("vessel pressure bar(a)", None, ["bar", "absolute"]),
    ("supply pressure", "psi(g)", ["psi", "gauge"]),
    ("feed rate m3/h(a)", None, [None, None]),               # suffix on a non-pressure unit: unknown, not a guess
    ("motor current", "amps", ["ampere", None]),
])
def test_v2_pressure_reference_parsing(desc, unit, v2):
    assert _profile(desc, unit, 2) == v2


def test_v1_parsing_unchanged():
    assert _profile("line pressure kPa(g)", None, 1)[0] == "g"     # frozen v1 defect preserved for reproduction


def test_v2_config_and_v1_defaults():
    v1, v2 = VistaConfig(), VistaConfig.v2()
    assert (v1.angle_ambiguity_abstain, v1.order_independent, v1.applicability_gate, v1.obligation_policy) == (False, False, False, "full")
    assert (v2.angle_ambiguity_abstain, v2.order_independent, v2.applicability_gate, v2.obligation_policy) == (True, True, True, "full")
    assert VistaConfig.v2(closed_world=True).closed_world


def test_obligation_policy():
    from vista.schema import Attribute, Schema, Mapping, Transform
    from vista.validation.engine import Vista
    src = Schema("s", "source", "f", attributes=[Attribute(name="p", description="line pressure", datatype="float",
                                                         unit="kPa", sample_values=[101.0, 102.0])])
    tgt = Schema("t", "target", "f", attributes=[Attribute(name="T/Pressure", description="gauge pressure", datatype="float",
                                                         unit="PASCAL", extra={"category": "SAMPLE", "type": "PRESSURE"})])
    m = Mapping("T/Pressure", "p", Transform.from_any({"op": "convert", "from": "kPa", "to": "Pa"}))
    full = Vista(src, tgt, VistaConfig()).decide(m)
    dim = Vista(src, tgt, VistaConfig(obligation_policy="dimensional")).decide(m)
    assert "C4_pressure_ref" in full.unmet_obligations and full.outcome == "ABSTAIN"
    assert "C4_pressure_ref" not in dim.unmet_obligations and dim.outcome.startswith("ACCEPT")
    with pytest.raises(ValueError):
        Vista(src, tgt, VistaConfig(obligation_policy="bogus")).decide(m)


def test_evaluate_v2_guard():
    env = {k: v for k, v in os.environ.items() if k != "VISTA_VERSION"}
    r = subprocess.run([sys.executable, "scripts/evaluate.py", "--pairs", "none", "--out", "/dev/null", "--v2"],
                       capture_output=True, text=True, env=env, cwd=ROOT)
    assert r.returncode != 0 and "VISTA_VERSION=2" in (r.stderr + r.stdout)


# ---------------------------------------------------------------- multiple defensible references
def test_alternative_reference_scoring():
    g = {"sources": ["cdp"], "status": "ambiguous", "tags": [], "src_unit": "mbar", "target_unit": "PASCAL"}
    inst = [{"cdp": 11.9}, {"cdp": 12.0}]
    bar = {"op": "convert", "from": "bar", "to": "Pa"}
    mbar = {"op": "convert", "from": "mbar", "to": "Pa"}
    assert not score_decision("ACCEPT", "cdp", bar, g, inst)["correct"]
    assert score_decision("ACCEPT", "cdp", mbar, g, inst)["correct"]
    g2 = dict(g, alternatives=[{"src_unit": "bar"}])
    assert score_decision("ACCEPT", "cdp", bar, g2, inst)["correct"]
    assert score_decision("ACCEPT", "cdp", mbar, g2, inst)["correct"]
    assert downstream_cells("ACCEPT", "cdp", bar, g2, inst)["cells_wrong"] == 0
    assert downstream_cells("ACCEPT", "cdp", bar, g, inst)["cells_wrong"] == 2
    assert "indeterminate" not in score_decision("ACCEPT", "cdp", bar, g, inst)
    assert score_decision("ACCEPT", "cdp", bar, dict(g, status="indeterminate"), inst)["indeterminate"]


def test_break_even_vectorised_matches_scalar():
    import importlib.util
    spec = importlib.util.spec_from_file_location("cv2", ROOT / "analysis/confirmatory_v2.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    cases = [(0.01, 0.30, 0.04, 0.09), (0.01, 0.05, 0.04, 0.09), (0.05, 0.30, 0.04, 0.09)]
    for c in cases:
        assert float(m.break_even_vec(*[np.array([v]) for v in c])[0]) == pytest.approx(break_even_ratio(*c))
