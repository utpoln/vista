"""Dataset C: controlled semantic stress tests (SYNTHETIC).

Generation principle (avoids circular evaluation):
  1. A latent world model fixes, for every source column, its true quantity kind, true unit,
     pressure reference, aggregation, actual/commanded role, identifier scope/entity and
     temporal role. Reference answers are computed from this latent truth only.
  2. A *surface renderer* turns latent columns into documentation (names, descriptions,
     unit strings) using one of two lexicons: DEV (used for development/pilot) and TEST
     (held-out phrasings and unit spellings, authored separately). VISTA's parser never
     reads the latent truth; unresolvable surface forms simply become UNKNOWN.
  3. Instance values are simulated from the latent quantities, so downstream errors
     (wrong unit, gauge vs absolute, max vs mean, processing vs event time, local vs
     global identifier) manifest as wrong integrated values.
Target elements are authentic MTConnect 2.7 DataItem types (standard units).
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/synthetic/dataset_c"
OUT_G = ROOT / "data/ground_truth"
MTC = {r["type"]: r for r in csv.DictReader(open(ROOT / "data/processed/mtconnect_sample_types.csv"))}
N_INST = 25
ATM_KPA = 101.325

# ----------------------------------------------------------------------------- lexicons
# unit variants: (surface string, pint unit, pressure_ref or None)
UNITS = {
    "dev": {
        "temperature": [("°C", "degC"), ("degC", "degC"), ("°F", "degF"), ("degF", "degF"), ("K", "kelvin")],
        "pressure_g": [("psig", "psi"), ("barg", "bar"), ("kPa", "kPa"), ("bar", "bar")],
        "pressure_a": [("psia", "psi"), ("bara", "bar"), ("kPa", "kPa")],
        "rotary": [("rpm", "revolution/minute"), ("rev/min", "revolution/minute")],
        "torque": [("N·m", "N*m"), ("Nm", "N*m"), ("lbf·ft", "lbf*ft"), ("kN·m", "kN*m")],
        "current": [("A", "A"), ("mA", "mA")], "voltage": [("V", "V"), ("kV", "kV")],
        "power": [("kW", "kW"), ("W", "W"), ("hp", "hp")], "energy": [("kWh", "kW*h"), ("Wh", "W*h"), ("MJ", "MJ")],
        "flow": [("L/min", "L/min"), ("l/s", "L/s"), ("m3/h", "m**3/h")], "massflow": [("kg/h", "kg/h"), ("kg/s", "kg/s")],
        "position": [("mm", "mm"), ("in", "inch")], "feedrate": [("mm/s", "mm/s"), ("in/s", "inch/s")],
        "humidity": [("%", "percent")], "acctime": [("h", "hour"), ("min", "minute"), ("s", "s")],
        "load": [("%", "percent")], "frequency": [("Hz", "Hz")], "mass": [("kg", "kg"), ("lb", "lb")],
    },
    "test": {
        "temperature": [("deg C", "degC"), ("Celsius", "degC"), ("deg F", "degF"), ("degrees Fahrenheit", "degF"), ("F", "degF"),
                        ("C", "degC"), ("Kelvin", "kelvin"), ("°R", "degR")],
        "pressure_g": [("psi(g)", "psi"), ("kPa(g)", "kPa"), ("PSI", "psi"), ("kgf/cm2", "kgf/cm**2"), ("MPa", "MPa")],
        "pressure_a": [("psi(a)", "psi"), ("bar(a)", "bar"), ("kPa abs", "kPa"), ("mbar", "mbar")],
        "rotary": [("RPM", "revolution/minute"), ("r/min", "revolution/minute"), ("1/min", "revolution/minute"), ("rps", "revolution/second")],
        "torque": [("N-m", "N*m"), ("ft-lb", "ft*lbf"), ("kNm", "kN*m"), ("N.m", "N*m")],
        "current": [("amps", "A"), ("A", "A"), ("mA", "mA")], "voltage": [("volts", "V"), ("V", "V")],
        "power": [("KW", "kW"), ("kW", "kW"), ("HP", "hp"), ("MW", "MW")], "energy": [("kW·h", "kW*h"), ("MWh", "MW*h"), ("kJ", "kJ")],
        "flow": [("lpm", "L/min"), ("gpm", "gallon/minute"), ("m³/h", "m**3/h")], "massflow": [("lb/s", "lb/s"), ("kg/min", "kg/minute")],
        "position": [("µm", "um"), ("inch", "inch"), ("cm", "cm")], "feedrate": [("m/min", "m/minute"), ("ipm", "inch/minute")],
        "humidity": [("%RH", "percent"), ("% r.h.", "percent")], "acctime": [("hrs", "hour"), ("minutes", "minute"), ("sec", "s")],
        "load": [("pct", "percent"), ("%", "percent")], "frequency": [("Hz", "Hz"), ("cps", "Hz")], "mass": [("g", "g"), ("lbs", "lb")],
    },
}
# description templates per latent property; {q}=quantity phrase, {c}=component
PHRASES = {
    "dev": {
        "plain": ["{c} {q}", "{q} of the {c}", "measured {q} at the {c}"],
        "mean": ["average {q} of the {c} over 1 min", "{c} {q}, mean value per minute"],
        "max": ["maximum {q} of the {c} over 1 min", "{c} {q}, peak value per minute"],
        "gauge": ["gauge pressure at the {c}", "{c} pressure relative to atmosphere"],
        "absolute": ["absolute pressure at the {c}", "{c} pressure relative to vacuum"],
        "event_time": ["time the measurement was taken", "sample acquisition time"],
        "processing_time": ["time the record was inserted into the database", "ingest time of the message"],
        "local_id": ["running number of the {e} assigned by the line controller", "row index"],
        "unique_id": ["serial number of the {e}"], "global_id": ["UUID of the {e}"],
        "commanded": ["commanded {q} of the {c}", "{c} {q} setpoint"], "actual": ["actual {q} of the {c}", "measured {q} of the {c}"],
        "array": ["{c} {q} waveform: {n} samples per record"],
    },
    "test": {
        "plain": ["{q}, {c}", "{c}: {q} reading", "{q} sensed at {c}"],
        "mean": ["{c} {q} (1-minute averaged)", "mean {q} at {c} across the logging interval", "{q} at {c}, averaged per 10 s window"],
        "max": ["{c} {q} (1-minute max)", "highest {q} at {c} within the logging interval"],
        "gauge": ["{c} pressure above ambient", "gage pressure, {c}"],
        "absolute": ["{c} pressure, absolute", "{c} absolute pressure reading"],
        "event_time": ["timestamp when the value was sampled by the sensor", "observation time reported by the PLC"],
        "processing_time": ["time the historian received the value", "server-side processing timestamp (ETL load)"],
        "local_id": ["sequence counter of the {e}, resets every shift", "local {e} number on this line"],
        "unique_id": ["serial no. of the {e}"], "global_id": ["globally unique identifier (GUID) of the {e}"],
        "commanded": ["{c} {q} demand", "requested {q}, {c}"], "actual": ["{c} {q}, actual", "physical {q} of {c}"],
        "array": ["{n}-point {q} trace per cycle at {c}"],
    },
}
QPHRASE = {"temperature": "temperature", "pressure_g": "pressure", "pressure_a": "pressure", "rotary": "rotational speed",
           "torque": "torque", "current": "current", "voltage": "voltage", "power": "power", "energy": "energy consumption",
           "flow": "volume flow", "massflow": "mass flow", "position": "position", "feedrate": "feed rate", "humidity": "relative humidity",
           "acctime": "operating time", "load": "load", "frequency": "frequency", "mass": "mass"}
ABBR = {"temperature": ["temp", "tmp", "t"], "pressure_g": ["press", "pres", "p"], "pressure_a": ["press", "pabs", "p"], "rotary": ["speed", "rpm", "n"],
        "torque": ["torque", "trq", "m"], "current": ["current", "curr", "i"], "voltage": ["voltage", "volt", "u"], "power": ["power", "pwr", "p"],
        "energy": ["energy", "enrg", "e"], "flow": ["flow", "flw", "q"], "massflow": ["mflow", "mdot", "w"], "position": ["pos", "position", "x"],
        "feedrate": ["feed", "fr", "f"], "humidity": ["rh", "hum", "h"], "acctime": ["runtime", "hours", "op_time"], "load": ["load", "ld", "l"],
        "frequency": ["freq", "f", "hz"], "mass": ["mass", "wt", "m"]}
ISA = {"temperature": "TT", "pressure_g": "PT", "pressure_a": "PT", "rotary": "ST", "torque": "WT", "current": "IT", "voltage": "ET",
       "power": "JT", "energy": "JQ", "flow": "FT", "massflow": "FT", "position": "ZT", "feedrate": "SI", "humidity": "MT",
       "acctime": "KQ", "load": "WI", "frequency": "SY", "mass": "WT"}
TARGET_TYPE = {"temperature": "TEMPERATURE", "pressure_g": "PRESSURE", "pressure_a": "PRESSURE_ABSOLUTE", "rotary": "ROTARY_VELOCITY",
               "torque": "TORQUE", "current": "AMPERAGE_AC", "voltage": "VOLTAGE_AC", "power": "WATTAGE", "energy": "ELECTRICAL_ENERGY",
               "flow": "FLOW", "position": "POSITION", "feedrate": "PATH_FEEDRATE", "humidity": "HUMIDITY_RELATIVE",
               "acctime": "ACCUMULATED_TIME", "load": "LOAD", "frequency": "FREQUENCY", "mass": "MASS"}
TARGET_UNIT_PINT = {"TEMPERATURE": "degC", "PRESSURE": "Pa", "PRESSURE_ABSOLUTE": "Pa", "ROTARY_VELOCITY": "revolution/minute",
                    "TORQUE": "N*m", "AMPERAGE_AC": "A", "VOLTAGE_AC": "V", "WATTAGE": "W", "ELECTRICAL_ENERGY": "W*s", "FLOW": "L/s",
                    "POSITION": "mm", "PATH_FEEDRATE": "mm/s", "HUMIDITY_RELATIVE": "percent", "ACCUMULATED_TIME": "s",
                    "LOAD": "percent", "FREQUENCY": "Hz", "MASS": "kg"}
# canonical value ranges (in target units)
RANGE = {"temperature": (20, 90), "pressure_g": (2e5, 8e5), "pressure_a": (3e5, 9e5), "rotary": (500, 3000), "torque": (10, 200),
         "current": (2, 40), "voltage": (380, 420), "power": (1e3, 50e3), "energy": (1e6, 9e7), "flow": (0.5, 20), "massflow": (0.1, 2.0),
         "position": (0, 500), "feedrate": (1, 50), "humidity": (20, 80), "acctime": (3600, 3.6e6), "load": (5, 95), "frequency": (45, 55),
         "mass": (1, 100)}
# dimension traps: target kind -> confusable kinds with a different dimension
TRAPS = {"power": ["current", "energy"], "current": ["voltage", "power"], "voltage": ["current"], "energy": ["power"],
         "flow": ["massflow"], "torque": ["power", "rotary"], "rotary": ["frequency", "torque"], "temperature": ["pressure_g"],
         "pressure_g": ["temperature"], "position": ["feedrate"], "feedrate": ["position"], "mass": ["massflow"], "load": ["power"]}
DOMAINS = {
    "dev": {"machine_tool": ["spindle", "X axis", "coolant system", "cutting tool"], "compressor": ["compressor", "drive motor", "air receiver", "dryer"],
            "pump_station": ["pump", "pump motor", "discharge line", "suction line"]},
    "test": {"furnace": ["burner", "combustion chamber", "exhaust stack", "combustion air fan"], "injection_molding": ["barrel", "mold", "hydraulic unit", "screw drive"],
             "packaging_line": ["conveyor", "heat sealer", "main drive", "film unwinder"], "chiller": ["evaporator", "condenser", "chiller compressor", "chilled water loop"],
             "extruder": ["extruder barrel zone 1", "die head", "screw drive motor", "melt pump"]},
}
QUANTITY_KINDS = ["temperature", "pressure_g", "rotary", "torque", "current", "power", "energy", "flow", "position", "feedrate",
                  "humidity", "acctime", "load", "frequency", "mass", "voltage"]
SCENARIOS = ["identity", "scale_conversion", "offset_conversion", "dimension_trap", "pressure_reference", "aggregation",
             "identifier", "temporal", "cardinality", "setpoint", "missing_metadata", "valid_non_match"]


class Gen:
    def __init__(self, seed: int, lex: str, domain: str, comps: list[str], pair_id: str):
        self.r = np.random.default_rng(seed)
        self.lex, self.domain, self.comps, self.pair_id = lex, domain, comps, pair_id
        self.cols, self.targets, self.gold = [], [], {}
        self.names = set()
        self.tag_counter = 100 + int(self.r.integers(0, 800))

    # ------------------------------------------------------------- surface rendering
    def pick(self, xs):
        return xs[int(self.r.integers(0, len(xs)))]

    def name_for(self, kind, comp, suffix=""):
        style = self.pick(["snake", "camel", "verbose"] + (["isa", "isa"] if self.lex == "test" else []))
        cabbr = "".join(w[:3] for w in comp.split()[:2]).lower()
        q = self.pick(ABBR.get(kind, [kind]))
        if style == "snake":
            n = f"{cabbr}_{q}{('_' + suffix) if suffix else ''}"
        elif style == "camel":
            n = "".join(w.capitalize() for w in comp.split()) + q.capitalize() + suffix.capitalize()
        elif style == "verbose":
            n = f"{comp.capitalize()} {QPHRASE.get(kind, kind)}{(' ' + suffix) if suffix else ''}"
        else:
            self.tag_counter += 1
            n = f"{ISA.get(kind, 'XT')}-{self.tag_counter}{suffix[:1].upper() if suffix else ''}"
        while n in self.names:
            n += "_2"
        self.names.add(n)
        return n

    def describe(self, prop, kind=None, comp="", ent="", n=0):
        tpl = self.pick(PHRASES[self.lex][prop])
        return tpl.format(q=QPHRASE.get(kind, kind or ""), c=comp, e=ent, n=n)

    def unit_choice(self, kind, avoid_identity_with=None, force_identity=False):
        if force_identity:
            target = TARGET_UNIT_PINT[TARGET_TYPE[kind]]
            opts = [u for u in UNITS[self.lex][kind] if u[1] == target] or [u for u in UNITS["dev"][kind] if u[1] == target]
            if opts:
                return self.pick(opts)
        opts = UNITS[self.lex][kind]
        if avoid_identity_with:
            o2 = [u for u in opts if u[1] != avoid_identity_with]
            opts = o2 or opts
        return self.pick(opts)

    def place_unit(self, col, surf, missing=False):
        """Document the unit in the unit field, in the name, or in the description."""
        if missing:
            return
        where = self.pick(["field", "field", "field", "name", "desc"])
        if where == "field":
            col["unit"] = surf
        elif where == "name" and not col["name"].startswith(tuple(ISA.values())):
            self.names.discard(col["name"]); col["name"] = f"{col['name']} [{surf}]"; self.names.add(col["name"])
        else:
            col["description"] = f"{col['description']} in {surf}"

    # ------------------------------------------------------------- latent columns
    def add_quantity(self, kind, comp, prop="plain", unit=None, missing=False, ref=None, agg=None, setpoint=None,
                     array_n=None, suffix=""):
        surf, pu = unit or self.unit_choice(kind)
        col = {"name": self.name_for(kind, comp, suffix), "datatype": "float",
               "description": self.describe("array" if array_n else prop, kind, comp, n=array_n or 0)}
        if array_n:
            col["structure"] = f"array[{array_n}]"
        self.place_unit(col, surf, missing)
        latent = {"kind": kind, "unit": pu, "ref": ref, "agg": agg or ("array" if array_n else "instantaneous"),
                  "setpoint": setpoint, "array_n": array_n, "comp": comp}
        self.cols.append((col, latent))
        return col["name"]

    def add_id(self, ent, scope):
        prop = {"local": "local_id", "unique": "unique_id", "global": "global_id"}[scope]
        nm = self.name_for("id", ent, "")
        nm2 = {"local": self.pick([f"{ent.split()[0]}_no", f"{ent.split()[0]}_seq", f"{ent.split()[0].capitalize()}Number"]),
               "unique": self.pick([f"{ent.split()[0]}_serial", f"{ent.split()[0].capitalize()}SN", f"{ent.split()[0]}_id"]),
               "global": self.pick([f"{ent.split()[0]}_guid", f"{ent.split()[0].capitalize()}UUID", f"{ent.split()[0]}_uid"])}[scope]
        self.names.discard(nm)
        while nm2 in self.names:
            nm2 += "_2"
        self.names.add(nm2)
        col = {"name": nm2, "datatype": "integer" if scope == "local" else "string", "description": self.describe(prop, ent=ent)}
        self.cols.append((col, {"kind": "id", "scope": scope, "entity": ent}))
        return nm2

    def add_time(self, role):
        nm = self.pick({"event_time": ["ts", "timestamp", "sample_time", "t_meas"], "processing_time": ["ts_ingest", "load_ts", "received_at", "insert_time"]}[role])
        while nm in self.names:
            nm += "_2"
        self.names.add(nm)
        col = {"name": nm, "datatype": "timestamp", "description": self.describe(role)}
        self.cols.append((col, {"kind": "time", "role": role}))
        return nm

    # ------------------------------------------------------------- target elements
    def add_target(self, ttype, comp, statistic=None, subtype=None, gold_sources=(), src=None, scenario="", status="synthetic"):
        if (ttype, comp, statistic, subtype) in getattr(self, "_tkeys", set()):
            # an identical target element would make the pair ambiguous by construction: skip it and
            # remove the source columns created for it so that they act as plain distractors
            return None
        self._tkeys = getattr(self, "_tkeys", set()) | {(ttype, comp, statistic, subtype)}
        name = f"{''.join(w.capitalize() for w in comp.split())}/{ttype.title().replace('_', '')}"
        if statistic:
            name += f".{statistic.lower()}"
        if subtype:
            name += f".{subtype.lower()}"
        while any(t["name"] == name for t in self.targets):
            name += "_2"
        if ttype == "TIMESTAMP":
            t = {"name": name, "category": "OBSERVATION_ATTRIBUTE", "type": "TIMESTAMP", "datatype": "timestamp",
                 "description": f"MTConnect observation timestamp: 'The time the event occurred or recorded' (UTC). Component: {comp}."}
        elif ttype in MTC:
            t = {"name": name, "category": "SAMPLE", "type": ttype, "unit": MTC[ttype]["units"], "datatype": "float",
                 "description": f"MTConnect {ttype}: {MTC[ttype]['definition']} Component: {comp}."}
        else:
            defs = {"PART_UNIQUE_ID": "identifier given to a distinguishable, individual part.",
                    "DEVICE_UUID": "identifier of another piece of equipment that is temporarily associated with a component of this piece of equipment to perform a particular function.",
                    "PROCESS_OCCURRENCE_ID": "identifier of a process being executed by the device."}
            t = {"name": name, "category": "EVENT", "type": ttype, "datatype": "string", "description": f"MTConnect {ttype}: {defs[ttype]} Component: {comp}."}
        if statistic:
            t["statistic"] = statistic; t["description"] += f" Statistic: {statistic} over the reporting interval."
        if subtype:
            t["subtype"] = subtype; t["description"] += f" subType: {subtype}."
        self.targets.append(t)
        lat = src
        self.gold[name] = {"sources": list(gold_sources), "src_unit": lat["unit"] if lat and "unit" in lat else None,
                           "reduce": ("mean" if (lat and lat.get("array_n")) else None), "status": status, "tags": [scenario],
                           "rationale": f"latent truth ({scenario})", "ops": None, "target_unit": t.get("unit")}
        return name

    def latent_of(self, colname):
        for c, l in self.cols:
            if c["name"] == colname:
                return l
        return None

    # ------------------------------------------------------------- scenarios
    def scenario(self, sc):
        comp = self.pick(self.comps)
        kinds = [k for k in QUANTITY_KINDS]
        if sc == "identity":
            ok = [k for k in kinds if k != "pressure_g" and any(u[1] == TARGET_UNIT_PINT[TARGET_TYPE[k]]
                  for u in UNITS[self.lex][k] + UNITS["dev"][k])]
            k = self.pick(ok)
            c = self.add_quantity(k, comp, unit=self.unit_choice(k, force_identity=True))
            self.add_target(TARGET_TYPE[k], comp, gold_sources=[c], src=self.latent_of(c), scenario=sc)
        elif sc == "scale_conversion":
            k = self.pick(["pressure_g", "power", "energy", "flow", "position", "feedrate", "acctime", "torque", "current", "mass"])
            u = self.unit_choice(k, avoid_identity_with=TARGET_UNIT_PINT[TARGET_TYPE[k]])
            c = self.add_quantity(k, comp, prop="gauge" if k == "pressure_g" else "plain", unit=u, ref="gauge" if k == "pressure_g" else None)
            self.add_target(TARGET_TYPE[k], comp, gold_sources=[c], src=self.latent_of(c), scenario=sc)
        elif sc == "offset_conversion":
            u = self.unit_choice("temperature", avoid_identity_with="degC")
            c = self.add_quantity("temperature", comp, unit=u)
            self.add_target("TEMPERATURE", comp, gold_sources=[c], src=self.latent_of(c), scenario=sc)
        elif sc == "dimension_trap":
            k = self.pick(list(TRAPS)); trap = self.pick(TRAPS[k])
            t_c = self.add_quantity(trap, comp, prop="gauge" if trap == "pressure_g" else "plain", ref="gauge" if trap == "pressure_g" else None)
            if self.r.random() < 0.5:   # correct column also present
                c = self.add_quantity(k, comp, prop="gauge" if k == "pressure_g" else "plain", ref="gauge" if k == "pressure_g" else None)
                self.add_target(TARGET_TYPE[k], comp, gold_sources=[c], src=self.latent_of(c), scenario=sc)
            else:
                self.add_target(TARGET_TYPE[k], comp, gold_sources=[], scenario=sc)
        elif sc == "pressure_reference":
            want = self.pick(["PRESSURE", "PRESSURE_ABSOLUTE"])
            ug, ua = self.unit_choice("pressure_g"), self.unit_choice("pressure_a")
            g = self.add_quantity("pressure_g", comp, prop="gauge", unit=ug, ref="gauge", suffix="g" if self.r.random() < 0.3 else "")
            both = self.r.random() < 0.6
            a = self.add_quantity("pressure_a", comp, prop="absolute", unit=ua, ref="absolute", suffix="a" if self.r.random() < 0.3 else "") if both else None
            if want == "PRESSURE":
                self.add_target(want, comp, gold_sources=[g], src=self.latent_of(g), scenario=sc)
            else:
                self.add_target(want, comp, gold_sources=[a] if a else [], src=self.latent_of(a) if a else None, scenario=sc)
        elif sc == "aggregation":
            k = self.pick(["temperature", "power", "current", "flow", "rotary", "torque"])
            u = self.unit_choice(k)
            mean_c = self.add_quantity(k, comp, prop="mean", unit=u, agg="mean", suffix="avg")
            max_c = self.add_quantity(k, comp, prop="max", unit=u, agg="max", suffix="max")
            want = self.pick(["AVERAGE", "MAXIMUM", None])
            if want == "AVERAGE":
                self.add_target(TARGET_TYPE[k], comp, statistic="AVERAGE", gold_sources=[mean_c], src=self.latent_of(mean_c), scenario=sc)
            elif want == "MAXIMUM":
                self.add_target(TARGET_TYPE[k], comp, statistic="MAXIMUM", gold_sources=[max_c], src=self.latent_of(max_c), scenario=sc)
            else:
                self.add_target(TARGET_TYPE[k], comp, gold_sources=[], scenario=sc)  # only aggregates available
        elif sc == "identifier":
            ent = self.pick(["part", "workpiece", "machine", "asset"])
            if ent in ("part", "workpiece"):
                loc = self.add_id(ent, "local")
                uniq = self.add_id(ent, "unique") if self.r.random() < 0.6 else None
                self.add_target("PART_UNIQUE_ID", ent, gold_sources=[uniq] if uniq else [], src=self.latent_of(uniq) if uniq else None, scenario=sc)
            else:
                loc = self.add_id(ent, "local")
                glob = self.add_id(ent, "global") if self.r.random() < 0.6 else None
                self.add_target("DEVICE_UUID", ent, gold_sources=[glob] if glob else [], src=self.latent_of(glob) if glob else None, scenario=sc)
        elif sc == "temporal":
            proc = self.add_time("processing_time")
            ev = self.add_time("event_time") if self.r.random() < 0.6 else None
            self.add_target("TIMESTAMP", self.domain.replace("_", " "), gold_sources=[ev] if ev else [], src=self.latent_of(ev) if ev else None, scenario=sc)
        elif sc == "cardinality":
            k = self.pick(["current", "pressure_g", "temperature", "power"])
            n = int(self.pick([20, 50, 100]))
            c = self.add_quantity(k, comp, unit=self.unit_choice(k), array_n=n, ref="gauge" if k == "pressure_g" else None)
            if k == "pressure_g":
                self.cols[-1][0]["description"] += " (gauge)"
            if self.r.random() < 0.6:
                self.add_target(TARGET_TYPE[k], comp, statistic="AVERAGE", gold_sources=[c], src=self.latent_of(c), scenario=sc)
            else:
                self.add_target(TARGET_TYPE[k], comp, gold_sources=[], scenario=sc)  # instantaneous target, only per-record arrays
        elif sc == "setpoint":
            k = self.pick(["rotary", "temperature", "feedrate"])
            u = self.unit_choice(k)
            act = self.add_quantity(k, comp, prop="actual", unit=u, setpoint="actual", suffix="act")
            cmd = self.add_quantity(k, comp, prop="commanded", unit=u, setpoint="commanded", suffix="sp")
            want = self.pick(["ACTUAL", "COMMANDED"])
            src = act if want == "ACTUAL" else cmd
            self.add_target(TARGET_TYPE[k], comp, subtype=want, gold_sources=[src], src=self.latent_of(src), scenario=sc)
        elif sc == "missing_metadata":
            k = self.pick(["temperature", "power", "flow", "torque", "position"])
            c = self.add_quantity(k, comp, unit=self.unit_choice(k), missing=True)
            self.add_target(TARGET_TYPE[k], comp, gold_sources=[c], src=self.latent_of(c), scenario=sc)
        elif sc == "valid_non_match":
            k = self.pick(kinds)
            self.add_target(TARGET_TYPE[k], comp, gold_sources=[], scenario=sc)

    def fillers(self, n):
        for _ in range(n):
            k = self.pick(QUANTITY_KINDS); comp = self.pick(self.comps)
            if any(l.get("kind") == k and l.get("comp") == comp for _, l in self.cols):
                continue
            self.add_quantity(k, comp, ref="gauge" if k == "pressure_g" else None,
                              prop="gauge" if k == "pressure_g" else "plain")

    # ------------------------------------------------------------- instances
    def instances(self):
        from vista.units import UREG  # pint only used to simulate values in the latent unit
        rows = []
        base_t = np.datetime64("2026-03-01T08:00:00")
        canon = {}
        for i in range(N_INST + 3):
            rec = {}
            t_event = base_t + np.timedelta64(int(i * 60 + self.r.integers(0, 5)), "s")
            for col, lat in self.cols:
                k = lat["kind"]
                if k == "id":
                    rec[col["name"]] = (int(i + 1) if lat["scope"] == "local" else
                                        (f"SN-{self.pair_id[-3:]}-{int(self.r.integers(10000, 99999))}" if lat["scope"] == "unique"
                                         else f"{int(self.r.integers(0, 16**8)):08x}-{int(self.r.integers(0, 16**4)):04x}-4{int(self.r.integers(0, 16**3)):03x}-a{int(self.r.integers(0, 16**3)):03x}-{int(self.r.integers(0, 16**12)):012x}"))
                elif k == "time":
                    dt = t_event if lat["role"] == "event_time" else t_event + np.timedelta64(int(self.r.integers(2, 600)), "s")
                    rec[col["name"]] = str(dt)
                else:
                    key = (k if k != "pressure_a" else "pressure_g", lat["comp"])
                    if key not in canon:
                        lo, hi = RANGE[k if k != "pressure_a" else "pressure_g"]
                        canon[key] = self.r.uniform(lo, hi, size=N_INST + 3)
                    base = canon[key][i]
                    tunit = TARGET_UNIT_PINT[TARGET_TYPE.get(k, "MASS")] if k != "massflow" else "kg/s"
                    if k == "pressure_a":
                        base = base + ATM_KPA * 1000.0    # absolute = gauge + atmosphere
                    if lat["agg"] == "max":
                        base = base * (1 + self.r.uniform(0.03, 0.12))
                    if lat.get("setpoint") == "commanded":
                        base = round(base, -1) if base > 100 else round(base)
                    elif lat.get("setpoint") == "actual":
                        base = base * (1 + self.r.normal(0, 0.01))
                    if lat.get("array_n"):
                        wave = base * (1 + 0.05 * np.sin(np.linspace(0, 6.28, lat["array_n"])) + self.r.normal(0, 0.01, lat["array_n"]))
                        vals = UREG.Quantity(wave, tunit).to(lat["unit"]).magnitude
                        rec[col["name"]] = [round(float(v), 5) for v in vals]
                    else:
                        v = UREG.Quantity(base, tunit).to(lat["unit"]).magnitude
                        rec[col["name"]] = round(float(v), 5)
            rows.append(rec)
        return rows


def build_pair(pair_id, seed, lex, domain, comps, scenarios):
    g = Gen(seed, lex, domain, comps, pair_id)
    for sc in scenarios:
        g.scenario(sc)
    g.fillers(int(g.r.integers(2, 5)))
    order = g.r.permutation(len(g.cols))
    cols = [g.cols[i] for i in order]
    g.cols = cols
    inst = g.instances()
    attrs = []
    for col, lat in g.cols:
        a = dict(col)
        vals = [inst[i][col["name"]] for i in range(3)]
        if col.get("structure"):
            vals = [v[:6] for v in vals[:2]]
        a["sample_values"] = vals
        attrs.append(a)
    src = {"schema_id": f"{pair_id}_source", "role": "source", "family": domain,
           "description": f"Synthetic {domain.replace('_', ' ')} telemetry export (Dataset C, generated; not real plant data).", "attributes": attrs}
    order_t = g.r.permutation(len(g.targets))
    tgt = {"schema_id": f"{pair_id}_target", "role": "target", "family": domain,
           "description": "MTConnect 2.7 device information model (synthetic selection of standard DataItem types).",
           "attributes": [g.targets[i] for i in order_t]}
    latent = {c["name"]: l for c, l in g.cols}
    return src, tgt, inst[3:], g.gold, latent


def main():
    OUT.mkdir(parents=True, exist_ok=True); OUT_G.mkdir(parents=True, exist_ok=True)
    plan = []  # (split, lex, n_pairs, seed_base, domains)
    plan.append(("dev", "dev", 10, 1000, DOMAINS["dev"]))
    plan.append(("pilot", "dev", 6, 2000, DOMAINS["dev"]))
    plan.append(("test", "test", 40, 3000, DOMAINS["test"]))
    gold_all, index, latents = {}, [], {}
    for split, lex, n, sb, doms in plan:
        dnames = list(doms)
        for j in range(n):
            dom = dnames[j % len(dnames)]
            rng = np.random.default_rng(sb + j)
            # each pair covers 8 scenarios; scenario multiset balanced across the split
            scs = list(rng.choice(SCENARIOS, size=8, replace=False))
            pid = f"C_{split}_{j:02d}"
            src, tgt, inst, gold, lat = build_pair(pid, sb + j, lex, dom, doms[dom], scs)
            pair = {"pair_id": pid, "dataset": "C", "family": dom, "split": split, "lexicon": lex, "source": src, "target": tgt}
            (OUT / f"{pid}.json").write_text(json.dumps(pair, indent=1, ensure_ascii=False))
            (OUT / f"{pid}_instances.json").write_text(json.dumps(inst, ensure_ascii=False))
            gold_all[pid] = gold; latents[pid] = lat
            index.append({"pair_id": pid, "split": split, "family": dom, "lexicon": lex, "n_source": len(src["attributes"]),
                          "n_target": len(tgt["attributes"]), "scenarios": ";".join(scs)})
    (OUT_G / "dataset_c_gold.json").write_text(json.dumps(gold_all, indent=1, ensure_ascii=False))
    (OUT_G / "dataset_c_latent.json").write_text(json.dumps(latents, indent=1, ensure_ascii=False, default=str))
    import pandas as pd
    df = pd.DataFrame(index); df.to_csv(OUT / "index.csv", index=False)
    print(df.groupby("split")[["n_source", "n_target"]].agg(["count", "sum", "mean"]))


if __name__ == "__main__":
    main()
