"""Dimension labels for documented source units and MTConnect target units (evidence packaging only; no reference
decision depends on this file). Labels are an interpretation of the unit strings and are printed with them."""
import re

TARGET_DIM = {"CELSIUS": "temperature", "PASCAL": "pressure", "WATT": "power", "WATT_SECOND": "energy", "AMPERE": "current",
              "VOLT": "voltage", "HERTZ": "frequency", "LITER/SECOND": "volume flow", "PERCENT": "dimensionless",
              "MILLIMETER/SECOND^2": "acceleration", "MILLIMETER": "length", "DEGREE": "angle",
              "REVOLUTION/MINUTE": "rotational speed", "SECOND": "time", "VOLT_AMPERE": "power", "VOLT_AMPERE_REACTIVE": "power",
              "MILLILITER": "volume", "NEWTON_METER": "torque", "MILLIGRAM/CUBIC_MILLIMETER": "density", "MILLIMETER/SECOND": "velocity"}

UNIT_DIM = [  # (regex on the documented unit string, label); first match wins
    (r"^$", None), (r"celsius|°c|℃|degc|^oc$|°f|degr|kelvin|^k$", "temperature"),
    (r"^bar$|mbar|barg|^pa$|psi|mmh2o", "pressure"), (r"kvarh", "energy (reactive)"), (r"kwh|mwh", "energy"),
    (r"kvar|kva|^w$|watt|^kw$|^mw$|w m\*\*-2", "power"), (r"^a$|ampere", "current"), (r"^v$|volt", "voltage"),
    (r"hz", "frequency"), (r"l/h|m3/s|m\*\*3 h\*\*-1|gpm|cfm|l/min|liter per minute|sm3/h|m3/h", "volume flow"),
    (r"kg/s", "mass flow"), (r"kg/m3", "density"), (r"^m3$", "volume"), (r"g units|m/s²", "acceleration"),
    (r"^m/s$", "velocity"), (r"^mm$|^m$", "length"), (r"^deg$|degree", "angle"), (r"rpm|rev/s", "rotational speed"),
    (r"mm/min", "velocity"), (r"%|open\(0-1\)|cosphi|tanphi|^-$", "dimensionless"),
    (r"boolean|0, 0.5, or 1|shutdown|auto|integer", "state/enumeration"),
]


def unit_of(col: dict) -> str:
    u = (col.get("unit") or "").strip()
    if not u:                                     # provider CSV header: unit in trailing parentheses
        m = re.search(r"\(([^()]*)\)\s*$", col["name"])
        u = m.group(1) if m else ""
    return u


def dim_of(col: dict) -> str:
    u = unit_of(col).lower()
    if "mm or degree" in u:
        return "length or angle (per axis)"
    if "rpm or mm/min" in u:
        return "rotational speed or velocity (per axis)"
    for rx, lab in UNIT_DIM:
        if re.search(rx, u):
            return lab or "undocumented"
    return f"unrecognised unit '{unit_of(col)}'"


def compatible(dim: str, target_dim: str) -> bool:
    return target_dim in dim or (target_dim == "dimensionless" and dim in ("dimensionless",)) or \
        (dim == "undocumented")
