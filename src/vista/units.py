"""Unit parsing and conversion on top of Pint.

Design principles
* A unit string that cannot be resolved unambiguously yields ``None`` (unknown),
  never a guess.
* Symbols that are ambiguous in engineering documentation (``C`` = Celsius or
  coulomb, ``F`` = Fahrenheit or farad, ``Nm`` = newton-metre or nanometre)
  are resolved only when a quantity-kind cue from the attribute text agrees.
* The alias table is a *general* engineering vocabulary; it was frozen before
  held-out evaluation (see research/GROUND_TRUTH_PROTOCOL.md).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional

import pint

UREG = pint.UnitRegistry(autoconvert_offset_to_baseunit=True)
UREG.define("count = []")
UREG.define("cycle_count = []")
Q_ = UREG.Quantity


@dataclass(frozen=True)
class ParsedUnit:
    pint_expr: str                 # expression understood by pint
    pressure_ref: Optional[str]    # "absolute" | "gauge" | None (from the unit itself, e.g. psia)
    raw: str

    @property
    def unit(self):
        return UREG.Unit(self.pint_expr) if self.pint_expr != "dimensionless" else UREG.dimensionless

    @property
    def dimensionality(self):
        return UREG.Quantity(1, self.pint_expr).dimensionality


# MTConnect UnitEnum -> pint (target-side vocabulary; unambiguous by standard)
MTCONNECT_UNITS = {
    "CELSIUS": "degC", "PASCAL": "Pa", "PASCAL/SECOND": "Pa/s", "REVOLUTION/MINUTE": "revolution/minute",
    "NEWTON_METER": "N*m", "NEWTON": "N", "AMPERE": "A", "VOLT": "V", "WATT": "W", "WATT_SECOND": "W*s",
    "LITER/SECOND": "L/s", "MILLIMETER": "mm", "MILLIMETER/SECOND": "mm/s", "MILLIMETER/SECOND^2": "mm/s**2",
    "SECOND": "s", "PERCENT": "percent", "KILOGRAM": "kg", "HERTZ": "Hz", "DEGREE": "degree",
    "DEGREE/SECOND": "degree/s", "DEGREE/SECOND^2": "degree/s**2", "MILLILITER": "mL",
    "CUBIC_MILLIMETER": "mm**3", "CUBIC_MILLIMETER/SECOND": "mm**3/s", "MILLIGRAM": "mg",
    "MILLIGRAM/CUBIC_MILLIMETER": "mg/mm**3", "MILLIGRAM/LITER": "mg/L", "GRAM/CUBIC_METER": "g/m**3",
    "OHM": "ohm", "OHM_METER": "ohm*m", "SIEMENS/METER": "S/m", "COULOMB": "C", "DECIBEL": "dimensionless",
    "VOLT_AMPERE": "V*A", "VOLT_AMPERE_REACTIVE": "V*A", "COUNT": "count", "COUNT/SECOND": "count/s",
    "PASCAL_SECOND": "Pa*s", "MICRO_RADIAN": "microradian", "MILLIMETER/REVOLUTION": "mm/revolution",
    "KILOWATT": "kW", "LITER": "L", "KILOWATT_HOUR": "kWh", "JOULE": "J", "GRAM": "g", "METER": "m",
}

# General engineering aliases (case-sensitive keys first, then lower-case lookup).
_ALIASES = {
    # temperature
    "°C": "degC", "degC": "degC", "deg C": "degC", "deg. C": "degC", "celsius": "degC", "degrees celsius": "degC",
    "degree celsius": "degC", "°F": "degF", "degF": "degF", "deg F": "degF", "fahrenheit": "degF",
    "degrees fahrenheit": "degF", "K": "kelvin", "kelvin": "kelvin", "°R": "degR", "degR": "degR",
    "rankine": "degR", "deg R": "degR", "°K": "kelvin",
    # pressure
    "Pa": "Pa", "kPa": "kPa", "MPa": "MPa", "hPa": "hPa", "bar": "bar", "mbar": "mbar", "millibar": "mbar",
    "psi": "psi", "kgf/cm2": "kgf/cm**2", "kgf/cm²": "kgf/cm**2", "mmHg": "mmHg", "cm Hg": "cmHg", "cmHg": "cmHg",
    "inHg": "inHg", "in Hg": "inHg", "inH2O": "inH2O", "mmH2O": "mmH2O", "atm": "atm", "torr": "torr",
    # rotation / frequency
    "rpm": "revolution/minute", "RPM": "revolution/minute", "r/min": "revolution/minute", "rev/min": "revolution/minute",
    "1/min": "1/minute", "Hz": "Hz", "kHz": "kHz", "rps": "revolution/second",
    # torque / force
    "N m": "N*m", "N·m": "N*m", "N.m": "N*m", "N-m": "N*m", "kN m": "kN*m", "kN·m": "kN*m", "kNm": "kN*m",
    "lbf ft": "lbf*ft", "lbf·ft": "lbf*ft", "ft lbf": "ft*lbf", "ft-lb": "ft*lbf", "N": "N", "kN": "kN", "lbf": "lbf",
    # electrical
    "A": "A", "mA": "mA", "V": "V", "kV": "kV", "mV": "mV", "W": "W", "kW": "kW", "MW": "MW", "hp": "hp",
    "kVA": "kV*A", "VA": "V*A", "kvar": "kV*A", "kVar": "kV*A", "kVAr": "kV*A",
    "Wh": "W*h", "kWh": "kW*h", "MWh": "MW*h", "MWH": "MW*h", "kVarh": "kV*A*h", "kvarh": "kV*A*h", "J": "J", "kJ": "kJ", "MJ": "MJ",
    "Ohm": "ohm", "ohm": "ohm", "Ω": "ohm",
    # flow / volume / mass
    "l/min": "L/min", "L/min": "L/min", "lpm": "L/min", "l/s": "L/s", "L/s": "L/s", "m3/h": "m**3/h", "m³/h": "m**3/h",
    "gpm": "gallon/minute", "GPM": "gallon/minute", "kg/s": "kg/s", "kg/h": "kg/h", "lbm/s": "lb/s", "lb/s": "lb/s",
    "L": "L", "l": "L", "mL": "mL", "kg": "kg", "g": "g", "lb": "lb", "mg/m3": "mg/m**3", "mg/m³": "mg/m**3",
    # length / speed / acceleration
    "mm": "mm", "cm": "cm", "m": "m", "µm": "um", "um": "um", "in": "inch", "inch": "inch", "ft": "ft",
    "mm/s": "mm/s", "m/s": "m/s", "in/s": "inch/s", "km/h": "km/h", "knots": "knot", "knot": "knot", "kn": "knot",
    "m/s2": "m/s**2", "m/s²": "m/s**2", "mm/s2": "mm/s**2", "g0": "standard_gravity",
    # time
    "s": "s", "sec": "s", "seconds": "s", "ms": "ms", "min": "minute", "minutes": "minute", "h": "hour",
    "hr": "hour", "hours": "hour", "d": "day", "days": "day",
    # dimensionless
    "%": "percent", "percent": "percent", "ppm": "ppm", "-": None, "--": None, "": None, "[ ]": None, "[]": None,
}
_PRESSURE_REF_UNITS = {"psia": ("psi", "absolute"), "psig": ("psi", "gauge"), "bara": ("bar", "absolute"),
                       "barg": ("bar", "gauge"), "bar(a)": ("bar", "absolute"), "bar(g)": ("bar", "gauge"),
                       "psi(a)": ("psi", "absolute"), "psi(g)": ("psi", "gauge"), "kPa(a)": ("kPa", "absolute"),
                       "kPa(g)": ("kPa", "gauge"), "kpa abs": ("kPa", "absolute"), "kpag": ("kPa", "gauge"),
                       "kpaa": ("kPa", "absolute"), "mbar(a)": ("mbar", "absolute")}
# Symbols whose meaning depends on the quantity kind
_AMBIGUOUS = {"C": {"temperature": "degC", "charge": "C"},
              "F": {"temperature": "degF", "capacitance": "farad"},
              "Nm": {"torque": "N*m", "length": "nm"},
              "R": {"temperature": "degR", "resistance": "ohm"},
              "S": {"time": "s", "conductance": "S"}}

_KIND_CUES = {
    "temperature": r"temp|temperature|thermal|°|degree|heat|egt",
    "torque": r"torque|moment",
    "charge": r"charge|coulomb",
    "capacitance": r"capacit",
    "length": r"length|wavelength|thickness|distance",
    "resistance": r"resist",
    "pressure": r"press|vacuum",
    "time": r"second|time|duration|midnight|elapsed",
    "conductance": r"conductan|siemens",
}


def normalize_text(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("Â°", "°").replace("º", "°").replace("˚", "°")
    s = re.sub(r"\s+", " ", s).strip()
    return s


def kind_cues(text: str) -> set[str]:
    t = (text or "").lower()
    return {k for k, pat in _KIND_CUES.items() if re.search(pat, t)}


def _try_pint(expr: str) -> Optional[str]:
    try:
        q = UREG.Quantity(1, expr)
        _ = q.dimensionality
        return expr
    except Exception:
        return None


@lru_cache(maxsize=4096)
def _parse_cached(raw: str, context: str) -> Optional[ParsedUnit]:
    s = normalize_text(raw)
    s = re.sub(r"^\[(.*)\]$", r"\1", s).strip()          # "[K]" -> "K"
    s = re.sub(r"^\((.*)\)$", r"\1", s).strip()          # "(%)" -> "%"
    if pressure_ref_aware():
        # VISTA v2: "kPa(g)", "bar (a)", "psi(g)" = pressure unit + reference; non-pressure bases are not accepted
        m = re.fullmatch(r"(.+?)\s*\(\s*([agAG])\s*\)", s)
        if m:
            base = _parse_cached(m.group(1), context)
            if base is not None and base.pressure_ref is None and _is_pressure(base):
                return ParsedUnit(base.pint_expr, "gauge" if m.group(2).lower() == "g" else "absolute", raw)
            return None
    if s.lower() in {k.lower() for k in _PRESSURE_REF_UNITS}:
        for k, (u, ref) in _PRESSURE_REF_UNITS.items():
            if k.lower() == s.lower():
                return ParsedUnit(u, ref, raw)
    if s in _AMBIGUOUS:
        cues = kind_cues(context)
        hits = [v for k, v in _AMBIGUOUS[s].items() if k in cues]
        if len(hits) == 1:
            return ParsedUnit(hits[0], None, raw)
        return None
    if parser_fix() and s.lower() in ("amp", "amps", "ampere", "amperes"):
        return ParsedUnit("ampere", None, raw)
    if s in MTCONNECT_UNITS:
        return ParsedUnit(MTCONNECT_UNITS[s], None, raw)
    if s in _ALIASES:
        v = _ALIASES[s]
        return ParsedUnit(v, None, raw) if v else None
    low = s.lower()
    for k, v in _ALIASES.items():
        if k.lower() == low and k not in _AMBIGUOUS:
            return ParsedUnit(v, None, raw) if v else None
    # last resort: let pint parse well-formed expressions (e.g. "kg/m**3")
    if re.fullmatch(r"[A-Za-z0-9_*/^ .()\-]+", s) and len(s) > 1:
        e = _try_pint(s.replace("^", "**"))
        if e:
            return ParsedUnit(e, None, raw)
    return None


def parse_unit(raw: Optional[str], context: str = "") -> Optional[ParsedUnit]:
    """Parse a documented unit string; ``context`` = name + description for disambiguation."""
    if raw is None:
        return None
    raw = str(raw)
    if not raw.strip():
        return None
    return _parse_cached(raw, context or "")


def unit_from_text(text: str) -> Optional[str]:
    """Extract a bracketed or parenthesised unit embedded in a name, e.g. 'Air temperature [K]'."""
    if not text:
        return None
    m = re.search(r"\[([^\]]{1,15})\]\s*$", text) or re.search(r"\(([^)]{1,12})\)\s*$", text)
    if m and parser_fix() and re.search(r"[A-Za-z]\s?\(\s*[agAG]\s*\)\s*$", text):
        if pressure_ref_aware():  # v2: return "kPa(g)" so the parser records the pressure reference
            m2 = re.search(r"([A-Za-z][A-Za-z0-9/.]*)\s?\(\s*([agAG])\s*\)\s*$", text)
            return f"{m2.group(1)}({m2.group(2).lower()})" if m2 else None
        return None  # post-hoc fix (T2): "kPa(g)" / "bar(a)" is a pressure-reference suffix, not a unit
    return m.group(1).strip() if m else None


def vista_version() -> int:
    """Implementation version: 1 = original experimental implementation (default, frozen at tag protocol-freeze
    plus disclosed fixes D10-D12); 2 = VISTA v2 (see VISTA_V2_CHANGELOG.md), selected with VISTA_VERSION=2."""
    import os
    return int(os.environ.get("VISTA_VERSION", "1"))


def parser_fix() -> bool:
    """Post-hoc parser corrections (correction round, tier T2), enabled with VISTA_PARSER_FIX=1 or VISTA_VERSION=2."""
    import os
    return os.environ.get("VISTA_PARSER_FIX", "0") == "1" or vista_version() >= 2


def pressure_ref_aware() -> bool:
    """v2: read gauge/absolute suffixes such as kPa(g), bar(a) as the unit's pressure reference."""
    return vista_version() >= 2


_PRESSURE_DIM = None


def _is_pressure(p: "ParsedUnit") -> bool:
    global _PRESSURE_DIM
    if _PRESSURE_DIM is None:
        _PRESSURE_DIM = UREG.Quantity(1, "pascal").dimensionality
    try:
        return p.dimensionality == _PRESSURE_DIM
    except Exception:  # noqa: BLE001
        return False


def same_dimension(a: ParsedUnit, b: ParsedUnit) -> bool:
    return a.dimensionality == b.dimensionality


def is_dimensionless(p: ParsedUnit) -> bool:
    return p.dimensionality == UREG.dimensionless.dimensionality


_ANGLE_UNITS = {"radian", "revolution", "degree", "turn", "arcminute", "arcsecond", "grade", "gradian"}


def _angle_units(expr: str) -> set:
    try:
        return {str(u) for u, _ in UREG.Quantity(1, expr).unit_items()} & _ANGLE_UNITS
    except Exception:  # noqa: BLE001
        return set()


def has_angle(expr: str) -> bool:
    return bool(_angle_units(expr))


def angle_convention_ambiguous(src: "ParsedUnit", dst: "ParsedUnit") -> bool:
    """True if converting src->dst depends on whether a bare 1/time is read as rotational frequency
    (revolutions per time, ISO 80000-3) or as angular velocity in rad/time (Pint/NIST SP 811 convention).
    This is the case when exactly one side carries an angle unit and the other is a plain reciprocal time."""
    if src is None or dst is None:
        return False
    a, b = has_angle(src.pint_expr), has_angle(dst.pint_expr)
    if a == b:
        return False
    try:
        plain = dst if a else src
        return UREG.Quantity(1, plain.pint_expr).dimensionality == UREG.Quantity(1, "1/second").dimensionality
    except Exception:  # noqa: BLE001
        return False


def unit_semantics() -> str:
    """'pint' (default, frozen behaviour) or 'rotational_frequency' (post-hoc sensitivity mode, set via
    VISTA_UNIT_SEMANTICS). In rotational_frequency mode a bare reciprocal time converted to or from a
    revolution-based unit is read as revolutions per time (1/min == r/min), following ISO 80000-3
    rotational frequency; conversions involving radians keep the 2*pi factor (angular velocity)."""
    import os
    return os.environ.get("VISTA_UNIT_SEMANTICS", "pint")


def convert_values(values, src: ParsedUnit, dst: ParsedUnit):
    """Convert numeric values from src to dst (offset units handled correctly)."""
    import numpy as np
    arr = np.asarray(values, dtype=float)
    se, de = src.pint_expr, dst.pint_expr
    if unit_semantics() == "rotational_frequency" and angle_convention_ambiguous(src, dst):
        rev_side_dst = has_angle(de)
        expr = de if rev_side_dst else se
        if _angle_units(expr) <= {"revolution", "turn"}:
            # revolution-based side: count revolutions as plain cycles (1 rev == 1)
            stripped = expr.replace("revolution", "1").replace("turn", "1")
            if rev_side_dst:
                de = stripped
            else:
                se = stripped
    q = UREG.Quantity(arr, se)
    return q.to(de).magnitude


def linear_coefficients(src: ParsedUnit, dst: ParsedUnit) -> tuple[float, float]:
    """Return (scale, offset) such that dst = scale*src + offset."""
    y0, y1 = convert_values([0.0, 1.0], src, dst)
    return float(y1 - y0), float(y0)
