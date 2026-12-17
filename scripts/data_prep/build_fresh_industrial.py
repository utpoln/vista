"""Build the fresh industrial validation pairs (dataset I) from public documentation and data.

Written AFTER the v2 freeze (tag v2-freeze), following FROZEN_V2_PROTOCOL.md section 2.1.
* Source schemas: column names exactly as in the data files. Per-column descriptions and units are copied verbatim
  from the provider's documentation, matched by exact column or signal name. A column without a matching entry gets
  no description. Defects in the documentation (e.g. a README naming columns that differ from the file) are kept,
  not corrected. The full documentation excerpt is also stored in the schema description.
* Targets: MTConnect 2.7 SAMPLE DataItems chosen from the documentation by the dataset builder (the AI assistant),
  plus distractor targets (sibling quantity, other statistic, other pressure reference, other actual/commanded role,
  or a quantity with no source). The builder records NO correspondence and NO reference: references come only from
  the independent human annotation (INDEPENDENT_ANNOTATION_PACKAGE.xlsx).
* Rows: from rows complete on the selected columns, sample values come from the first 3 rows and the 25 held-out
  instance rows are spaced evenly over the remaining rows.
* No VISTA code, baseline or LLM is run here.

usage: python scripts/data_prep/build_fresh_industrial.py   (reads data/fresh/industrial/raw/, git-ignored)
"""
from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data/fresh/industrial/raw"
OUT = ROOT / "data/fresh/industrial/processed"
MTC = pd.read_csv(ROOT / "data/processed/mtconnect_sample_types.csv").set_index("type")
SUBTYPES = {"ACTUAL", "COMMANDED", "TARGET", "PROGRAMMED", "ALTERNATING", "DIRECT"}
STATS = {"AVERAGE", "KURTOSIS", "MAXIMUM", "MEDIAN", "MINIMUM", "MODE", "RANGE", "ROOT_MEAN_SQUARE", "STANDARD_DEVIATION"}


def T(name, typ, comp_text, subtype=None, statistic=None, note=None):
    """A target DataItem; description = MTConnect definition + component (+ builder note on the component)."""
    assert typ in MTC.index, typ
    assert subtype is None or subtype in SUBTYPES, subtype
    assert statistic is None or statistic in STATS, statistic
    d = f"MTConnect {typ}: {MTC.loc[typ, 'definition']} Component: {comp_text}."
    if note:
        d += f" {note}"
    a = {"name": name, "category": "SAMPLE", "type": typ, "unit": MTC.loc[typ, "units"], "datatype": "float", "description": d}
    if subtype:
        a["subtype"] = subtype
    if statistic:
        a["statistic"] = statistic
    return a


def rows_for(df: pd.DataFrame, cols: list, n_inst=25):
    """Complete rows; preferably rows in which at most 10% of the numeric values are exactly zero (equipment off or
    idle), because all-zero rows cannot reveal a wrong scale factor. Falls back to all complete rows if fewer than
    28 such rows exist. Same rule for every family; fixed before any method was run."""
    x = df[cols].dropna().reset_index(drop=True)
    num = x.select_dtypes("number")
    if num.shape[1]:
        ok = (num == 0).mean(axis=1) <= 0.10
        if ok.sum() >= 3 + n_inst:
            x = x[ok].reset_index(drop=True)
    assert len(x) >= 3 + n_inst, (len(x), cols)
    samples = x.iloc[:3]
    rest = x.iloc[3:]
    idx = np.linspace(0, len(rest) - 1, n_inst).round().astype(int)
    return samples, rest.iloc[idx]


def jsonable(v):
    if isinstance(v, (np.floating, float)):
        return float(v)
    if isinstance(v, (np.integer,)):
        return int(v)
    return v if not isinstance(v, pd.Timestamp) else str(v)


def write_pair(pid, family, src_desc, attrs, df, targets, provenance):
    cols = [a["name"] for a in attrs]
    samples, inst = rows_for(df, cols)
    for a in attrs:
        a["sample_values"] = [jsonable(v) for v in samples[a["name"]].tolist()]
        a["datatype"] = a.get("datatype") or ("timestamp" if a["name"] in TIMECOLS else "float")
    pair = {"pair_id": pid, "dataset": "I", "family": family, "split": "fresh", "lexicon": "public-documentation",
            "provenance": provenance,
            "source": {"schema_id": f"{pid}_source", "role": "source", "family": family, "description": src_desc,
                       "attributes": attrs},
            "target": {"schema_id": f"{pid}_target", "role": "target", "family": family,
                       "description": "MTConnect 2.7 device information model (selection of standard DataItem types by the dataset builder).",
                       "attributes": targets}}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{pid}.json").write_text(json.dumps(pair, indent=1, ensure_ascii=False))
    rows = [{k: jsonable(v) for k, v in r.items()} for r in inst.to_dict("records")]
    (OUT / f"{pid}_instances.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False))
    return len(targets), len(attrs)


TIMECOLS = {"datetime", "Timestamp", "Date and time", "Datetime"}


# --------------------------------------------------------------------------- I_01 SKAB water-pump testbed
def skab():
    readme = (RAW / "skab/README.md").read_text()
    block = readme[readme.index("Columns in each data file are following:"):readme.index("Exploratory Data Analysis")]
    docs = {}
    for name, text in re.findall(r"- `([^`]+)` - (.+)", block):
        m = re.search(r"\(([^)]*)\)\s*$", text)
        docs[name] = (text.strip(), m.group(1) if m else None)
    df = pd.read_csv(RAW / "skab/valve1_0.csv", sep=";")
    cols = ["datetime", "Accelerometer1RMS", "Accelerometer2RMS", "Current", "Pressure", "Temperature", "Thermocouple",
            "Voltage", "Volume Flow RateRMS"]           # sensor columns; the anomaly/changepoint labels are excluded
    attrs = []
    for c in cols:
        a = {"name": c}
        if c in docs:
            a["description"], u = docs[c]
            if u and c != "datetime":
                a["unit"] = u
        attrs.append(a)
    desc = ("Skoltech Anomaly Benchmark (SKAB) water circulation testbed, file data/valve1/0.csv. Documentation (README, verbatim): "
            + re.sub(r"\s+", " ", block))
    targets = [
        T("Pump/Pressure", "PRESSURE", "water pump (outlet side of the circulation loop)"),
        T("Pump/PressureAbsolute", "PRESSURE_ABSOLUTE", "water pump (outlet side of the circulation loop)"),
        T("Motor/Temperature", "TEMPERATURE", "electric motor (body)"),
        T("Motor/Temperature.max", "TEMPERATURE", "electric motor (body)", statistic="MAXIMUM"),
        T("Coolant/Temperature", "TEMPERATURE", "circulating fluid"),
        T("Motor/AmperageAC", "AMPERAGE_AC", "electric motor"),
        T("Motor/AmperageDC", "AMPERAGE_DC", "electric motor"),
        T("Motor/VoltageAC", "VOLTAGE_AC", "electric motor"),
        T("Pump/Flow", "FLOW", "circulation loop"),
        T("Motor/Acceleration.rms", "ACCELERATION", "electric motor", statistic="ROOT_MEAN_SQUARE"),
        T("Pump/Acceleration.rms", "ACCELERATION", "water pump", statistic="ROOT_MEAN_SQUARE"),
        T("Pump/RotaryVelocity", "ROTARY_VELOCITY", "water pump shaft", subtype="ACTUAL"),
        T("Motor/Wattage", "WATTAGE", "electric motor"),
    ]
    return write_pair("I_01", "water_pump_testbed", desc, attrs, df, targets,
                      {"dataset": "SKAB (Skoltech Anomaly Benchmark)", "url": "https://github.com/waico/SKAB", "file": "data/valve1/0.csv",
                       "licence": "GPL-3.0 (repository licence)", "documentation": "README.md (column list)"})


# --------------------------------------------------------------------------- I_02 CIRA centrifugal pump A
def cira():
    readme = (RAW / "cira_pump/README.md").read_text()
    docs = {}
    for name, text, unit in re.findall(r"\|\s*`([^`]+)`\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|", readme):
        docs[name] = (text, None if unit.strip() == "-" else unit.strip())
    df = pd.read_csv(RAW / "cira_pump/A_2024-04-10.csv")
    attrs = []
    for c in df.columns:
        key = re.sub(r"^A_", "X_", c)                   # the README documents columns with the unit prefix 'X_'
        a = {"name": c}
        if key in docs or c in docs:
            a["description"], u = docs.get(key) or docs[c]
            if u:
                a["unit"] = u
        attrs.append(a)
    tbl = readme[readme.index("### Column Descriptions"):readme.index("---")]
    desc = ("Centrifugal pump A supplying demineralized water to the boilers of a heating plant (CIRA), file A_2024-04-10.csv. "
            "Documentation (README, verbatim, prefix X = pump label): " + re.sub(r"\s+", " ", tbl))
    targets = [
        T("Pump/Pressure", "PRESSURE", "centrifugal pump outlet"),
        T("Pump/PressureAbsolute", "PRESSURE_ABSOLUTE", "centrifugal pump outlet"),
        T("Environment/PressureAbsolute", "PRESSURE_ABSOLUTE", "plant room environment"),
        T("Environment/Temperature", "TEMPERATURE", "plant room environment"),
        T("Motor/Temperature", "TEMPERATURE", "pump drive motor casing"),
        T("Pump/Temperature", "TEMPERATURE", "pump casing at the accelerometer mounting"),
        T("Motor/Velocity", "VELOCITY", "pump drive motor (vibration)"),
        T("Motor/Displacement", "DISPLACEMENT", "pump drive motor (vibration)"),
        T("Motor/Acceleration.max", "ACCELERATION", "pump drive motor (vibration)", statistic="MAXIMUM"),
        T("Pump/Velocity", "VELOCITY", "centrifugal pump (vibration)"),
        T("Pump/Acceleration.max", "ACCELERATION", "centrifugal pump (vibration)", statistic="MAXIMUM"),
        T("Pump/Acceleration.rms", "ACCELERATION", "centrifugal pump (vibration)", statistic="ROOT_MEAN_SQUARE"),
        T("Pump/Flow", "FLOW", "centrifugal pump discharge"),
        T("Motor/AmperageAC", "AMPERAGE_AC", "pump drive motor"),
    ]
    return write_pair("I_02", "boiler_feed_pump", desc, attrs, df, targets,
                      {"dataset": "Centrifugal Pump Dataset (CIRA)", "url": "https://doi.org/10.5281/zenodo.15301820",
                       "file": "A_2024-04-10.csv", "licence": "CC-BY-4.0", "documentation": "README.md (column table)"})


# --------------------------------------------------------------------------- I_03 Kelmarsh wind turbine 1 (10-min SCADA)
KEL_COLS = ["Date and time", "Wind speed (m/s)", "Wind speed, Standard deviation (m/s)", "Wind speed, Maximum (m/s)",
            "Wind direction (°)", "Nacelle position (°)", "Energy Export (kWh)", "Energy Export counter (kWh)", "Power (kW)",
            "Turbine Power setpoint (kW)", "Power factor (cosphi)", "Reactive power (kvar)", "Front bearing temperature (°C)",
            "Rear bearing temperature (°C)", "Nacelle ambient temperature (°C)", "Nacelle temperature (°C)",
            "Gear oil temperature (°C)", "Gear oil inlet temperature (°C)", "Generator bearing front temperature (°C)",
            "Rotor speed (RPM)", "Generator RPM (RPM)", "Gear oil inlet pressure (bar)", "Grid frequency (Hz)",
            "Grid voltage (V)", "Voltage L1 / U (V)", "Current L1 / U (A)", "Blade angle (pitch position) A (°)"]


def greenbyte_csv(zpath: Path, member_pattern: str) -> tuple[pd.DataFrame, str]:
    z = zipfile.ZipFile(zpath)
    name = next(n for n in z.namelist() if re.search(member_pattern, n))
    raw = z.read(name).decode("utf-8")
    lines = raw.splitlines()
    head = [l for l in lines if l.startswith("#")]
    hdr = head[-1].lstrip("# ")
    body = "\n".join([hdr] + [l for l in lines if not l.startswith("#")])
    return pd.read_csv(io.StringIO(body)), "\n".join(head[:-1])


def kelmarsh_turbine():
    # 2021 export: the 2016 export lacks 4 of the selected signals (power set point, gear oil pressure, wind speed
    # statistics); the record states that not all signals are available for the entire period.
    df, header = greenbyte_csv(RAW / "kelmarsh/Kelmarsh_SCADA_2021_3087.zip", r"Turbine_Data_Kelmarsh_1_")
    missing = [c for c in KEL_COLS if c not in df.columns]
    assert not missing, missing
    mp = {r["Greenbyte Title"]: r for r in csv.DictReader(open(RAW / "kelmarsh/Kelmarsh_WT_dataSignalMapping.csv", encoding="utf-8"))}
    attrs = []
    for c in KEL_COLS:
        a = {"name": c}
        base = re.sub(r"\s*\([^()]*\)\s*$", "", c).split(",")[0].strip()   # Greenbyte title without unit/statistic
        if c in mp:                                     # titles that end in a parenthesis, e.g. 'Power factor (cosphi)'
            base = c
        if base in mp:
            r = mp[base]
            a["description"] = f"{r['Manufacturer Title']} (Greenbyte signal '{base}', ID {r['Greenbyte Signal ID']})"
            if r["Unit"]:
                a["unit"] = r["Unit"]
        attrs.append(a)
    rec = json.loads((RAW / "kelmarsh/zenodo_record.json").read_text())
    zdesc = re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", rec["metadata"]["description"]))[:420]
    desc = ("Kelmarsh wind farm, turbine Kelmarsh 1 (Senvion MM92), 10-minute SCADA export 2021 (Greenbyte). File header: "
            + re.sub(r"\s+", " ", header.replace("#", " ")) + " | Record description (Zenodo, verbatim excerpt): " + zdesc
            + " | Per-signal documentation: Kelmarsh_WT_dataSignalMapping.csv (Greenbyte title, manufacturer title, unit).")
    targets = [
        T("Turbine/Wattage", "WATTAGE", "wind turbine (active power output)", subtype="ACTUAL", statistic="AVERAGE"),
        T("Turbine/Wattage.target", "WATTAGE", "wind turbine (active power output)", subtype="TARGET"),
        T("Turbine/Wattage.max", "WATTAGE", "wind turbine (active power output)", statistic="MAXIMUM"),
        T("Turbine/ElectricalEnergy", "ELECTRICAL_ENERGY", "wind turbine (energy exported in the reporting interval)"),
        T("Turbine/PowerFactor", "POWER_FACTOR", "wind turbine grid connection"),
        T("Turbine/VoltAmpereReactive", "VOLT_AMPERE_REACTIVE", "wind turbine grid connection"),
        T("Grid/Frequency", "FREQUENCY", "wind turbine grid connection"),
        T("Grid/VoltageAC", "VOLTAGE_AC", "wind turbine grid connection (line voltage)"),
        T("PhaseA/VoltageAC", "VOLTAGE_AC", "wind turbine grid connection, phase A"),
        T("PhaseA/AmperageAC", "AMPERAGE_AC", "wind turbine grid connection, phase A"),
        T("Rotor/RotaryVelocity", "ROTARY_VELOCITY", "rotor (main shaft)", subtype="ACTUAL", statistic="AVERAGE"),
        T("Generator/RotaryVelocity", "ROTARY_VELOCITY", "generator shaft", subtype="ACTUAL", statistic="AVERAGE"),
        T("Rotor/RotaryVelocity.max", "ROTARY_VELOCITY", "rotor (main shaft)", subtype="ACTUAL", statistic="MAXIMUM"),
        T("Gearbox/Pressure", "PRESSURE", "gearbox lubrication oil inlet"),
        T("Gearbox/PressureAbsolute", "PRESSURE_ABSOLUTE", "gearbox lubrication oil inlet"),
        T("Gearbox/Temperature", "TEMPERATURE", "gearbox lubrication oil sump"),
        T("MainBearing/Temperature.front", "TEMPERATURE", "main (rotor axle) bearing, front"),
        T("MainBearing/Temperature.rear", "TEMPERATURE", "main (rotor axle) bearing, rear"),
        T("Nacelle/Temperature", "TEMPERATURE", "nacelle interior"),
        T("Environment/Temperature", "TEMPERATURE", "outdoor air at the nacelle"),
        T("Blade/Angle", "ANGLE", "rotor blade 1 (pitch)"),
        T("Nacelle/Angle", "ANGLE", "nacelle (yaw orientation)"),
        T("Rotor/Torque", "TORQUE", "rotor (main shaft)"),
        T("Gearbox/Acceleration", "ACCELERATION", "gearbox housing (vibration)"),
    ]
    return write_pair("I_03", "wind_turbine", desc, attrs, df, targets,
                      {"dataset": "Kelmarsh wind farm data (Cubico)", "url": "https://doi.org/10.5281/zenodo.5841834",
                       "file": "Kelmarsh_SCADA_2021_3087.zip / Turbine_Data_Kelmarsh_1_*.csv (27 of 464 columns, fixed list KEL_COLS)",
                       "licence": "CC-BY-4.0", "documentation": "file header, Kelmarsh_WT_dataSignalMapping.csv, record description"})


# --------------------------------------------------------------------------- I_04 Kelmarsh grid (fiscal) meter
def kelmarsh_grid():
    df, header = greenbyte_csv(RAW / "kelmarsh/Kelmarsh_Grid_3088.zip", r"Device_Data_Kelmarsh_Grid_Meter")
    attrs = [{"name": c} for c in df.columns]           # no per-column documentation exists beyond the column header
    desc = ("Kelmarsh wind farm site grid (fiscal) meter, Greenbyte export 2016-2021. File header: "
            + re.sub(r"\s+", " ", header.replace("#", " ")) + " | No per-column documentation is provided.")
    targets = [
        T("Meter/ElectricalEnergy", "ELECTRICAL_ENERGY", "site grid meter (energy exported in the reporting interval)"),
        T("Meter/ElectricalEnergy.total", "ELECTRICAL_ENERGY", "site grid meter (energy exported, accumulated since the meter's reference date)"),
        T("Meter/Wattage", "WATTAGE", "site grid meter (export power)", statistic="AVERAGE"),
        T("Meter/PowerFactor", "POWER_FACTOR", "site grid meter"),
        T("Meter/AccumulatedTime", "ACCUMULATED_TIME", "wind farm (operation)"),
        T("Meter/VoltageAC", "VOLTAGE_AC", "site grid meter"),
        T("Meter/AmperageAC", "AMPERAGE_AC", "site grid meter"),
        T("Meter/Frequency", "FREQUENCY", "site grid meter"),
        T("Meter/VoltAmpereReactive", "VOLT_AMPERE_REACTIVE", "site grid meter"),
    ]
    # rule applied to every family: a source column without any value in the export is not part of the schema
    # (here: the energy counter, the tanphi power factor, full-load hours and performance ratios are empty)
    attrs = [a for a in attrs if df[a["name"]].notna().any()]
    return write_pair("I_04", "wind_farm_grid_meter", desc, attrs, df, targets,
                      {"dataset": "Kelmarsh wind farm data (Cubico)", "url": "https://doi.org/10.5281/zenodo.5841834",
                       "file": "Kelmarsh_Grid_3088.zip / Device_Data_Kelmarsh_Grid_Meter_*.csv", "licence": "CC-BY-4.0",
                       "documentation": "file header only"})


# --------------------------------------------------------------------------- I_06 Kelmarsh production meter (PMU)
PMU_COLS = ["Date and time", "GMS Energy Export (kWh)", "GMS Energy Export counter (kWh)", "GMS Energy Import (kWh)",
            "GMS Power (kW)", "GMS Power setpoint (kW)", "GMS Power, Max (kW)", "GMS Power, StdDev (kW)",
            "GMS Power factor (tanphi)", "GMS Reactive power (kvar)", "GMS Voltage L1 (V)", "GMS Voltage L2 (V)",
            "GMS Voltage (V)", "GMS Voltage, Max (V)", "GMS Current L1 (A)", "GMS Current (A)", "GMS Current, Max (A)",
            "GMS Grid frequency (Hz)", "GMS Grid frequency, max (Hz)", "GMS Reactive Energy Export (kvarh)",
            "Equivalent Full Load Hours counter (s)", "GMS Apparent Power (kVA)"]


def kelmarsh_pmu():
    df, header = greenbyte_csv(RAW / "kelmarsh/Kelmarsh_PMU_3089.zip", r"Device_Data_Kelmarsh_PMU")
    assert not [c for c in PMU_COLS if c not in df.columns]
    attrs = [{"name": c} for c in PMU_COLS if df[c].notna().any()]   # same empty-column rule as I_04
    desc = ("Kelmarsh wind farm production meter (PMU, Senvion), 10-minute Greenbyte export 2016-2021. File header: "
            + re.sub(r"\s+", " ", header.replace("#", " ")) + " | No per-column documentation is provided.")
    targets = [
        T("Meter/Wattage", "WATTAGE", "wind farm production meter (active power)", subtype="ACTUAL", statistic="AVERAGE"),
        T("Meter/Wattage.target", "WATTAGE", "wind farm production meter (active power)", subtype="TARGET"),
        T("Meter/Wattage.max", "WATTAGE", "wind farm production meter (active power)", statistic="MAXIMUM"),
        T("Meter/Wattage.sd", "WATTAGE", "wind farm production meter (active power)", statistic="STANDARD_DEVIATION"),
        T("Meter/ElectricalEnergy", "ELECTRICAL_ENERGY", "wind farm production meter (energy exported in the reporting interval)"),
        T("Meter/ElectricalEnergy.total", "ELECTRICAL_ENERGY", "wind farm production meter (energy exported, accumulated since the meter's reference date)"),
        T("Meter/PowerFactor", "POWER_FACTOR", "wind farm production meter"),
        T("Meter/VoltAmpereReactive", "VOLT_AMPERE_REACTIVE", "wind farm production meter"),
        T("Meter/VoltAmpere", "VOLT_AMPERE", "wind farm production meter"),
        T("PhaseA/VoltageAC", "VOLTAGE_AC", "wind farm production meter, phase A (L1)"),
        T("PhaseB/VoltageAC", "VOLTAGE_AC", "wind farm production meter, phase B (L2)"),
        T("Meter/VoltageAC", "VOLTAGE_AC", "wind farm production meter"),
        T("Meter/VoltageAC.max", "VOLTAGE_AC", "wind farm production meter", statistic="MAXIMUM"),
        T("PhaseA/AmperageAC", "AMPERAGE_AC", "wind farm production meter, phase A (L1)"),
        T("PhaseC/AmperageAC", "AMPERAGE_AC", "wind farm production meter, phase C (L3)"),
        T("Meter/AmperageAC.max", "AMPERAGE_AC", "wind farm production meter", statistic="MAXIMUM"),
        T("Meter/Frequency", "FREQUENCY", "wind farm production meter (grid)"),
        T("Meter/Frequency.max", "FREQUENCY", "wind farm production meter (grid)", statistic="MAXIMUM"),
        T("Meter/AccumulatedTime", "ACCUMULATED_TIME", "wind farm (operation)"),
        T("Meter/AmperageDC", "AMPERAGE_DC", "wind farm production meter"),
    ]
    return write_pair("I_06", "wind_farm_production_meter", desc, attrs, df, targets,
                      {"dataset": "Kelmarsh wind farm data (Cubico)", "url": "https://doi.org/10.5281/zenodo.5841834",
                       "file": "Kelmarsh_PMU_3089.zip / Device_Data_Kelmarsh_PMU_*.csv (22 of 75 columns, fixed list PMU_COLS)",
                       "licence": "CC-BY-4.0", "documentation": "file header only"})


# --------------------------------------------------------------------------- I_05 LBNL fan coil unit (simulated)
def lbnl_fcu():
    txt = (RAW / "lbnl/FCU_inventory.txt").read_text()
    tab = txt[txt.index("Table 1 Data points summary"):txt.index("It is noted that")]
    docs = {}
    for line in tab.splitlines():
        m = re.match(r"\s*(\d+)\s+([A-Z_]+)\s{2,}(.+?)\s{2,}(\S.*?)\s{2,}([YN])\s*$", line)
        if m:
            docs[m.group(2)] = (m.group(3).strip(), m.group(4).strip())
    # rows whose description spans two lines in the PDF table (transcribed verbatim from Table 1)
    docs.update({"FCU_CTRL": ("FCU control modes (operate/setback/shutdown)", "0-Shutdown, 1-Operate, 2-Setback"),
                 "FCU_CVLV_DM": ("FCU cooling coil valve control signal (command)", "Open(0-1)"),
                 "FCU_HVLV_DM": ("FCU heating coil valve control signal (command)", "Open(0-1)"),
                 "FCU_DMPR_DM": ("FCU mixed air damper control signal (command)", "Open(0-1)")})
    z = zipfile.ZipFile(RAW / "lbnl/LBNL_FDD_Data_Sets_FCU.zip")
    df = pd.read_csv(z.open("LBNL_FDD_Dataset_FCU/FCU_FaultFree.csv"))
    tcol = df.columns[0]
    cols = list(df.columns)                             # every column; undocumented ones get no description
    attrs = []
    for c in cols:
        a = {"name": c}
        d = docs.get(c) or docs.get(c.upper())
        if d:
            a["description"] = d[0]
            a["unit"] = d[1]
        attrs.append(a)
    desc = ("LBNL fault detection and diagnostics data set, fan coil unit (FCU), fault-free simulation (HVACSIM+), file "
            "FCU_FaultFree.csv. Values are SIMULATED; the point documentation is the provider's inventory. Documentation "
            "(Table 1, verbatim): " + re.sub(r"\s+", " ", tab)[:3000])
    targets = [
        T("Room/Temperature", "TEMPERATURE", "conditioned room (zone air)", subtype="ACTUAL"),
        T("Room/Temperature.target", "TEMPERATURE", "conditioned room (zone air)", subtype="TARGET"),
        T("SupplyAir/Temperature", "TEMPERATURE", "fan coil unit discharge (supply) air"),
        T("ReturnAir/Temperature", "TEMPERATURE", "fan coil unit return air"),
        T("OutdoorAir/Temperature", "TEMPERATURE", "outdoor air"),
        T("CoolingCoil/Temperature.inlet", "TEMPERATURE", "chilled water entering the cooling coil"),
        T("CoolingCoil/Flow", "FLOW", "chilled water through the cooling coil"),
        T("CoolingValve/Openness", "OPENNESS", "cooling coil valve", subtype="ACTUAL"),
        T("CoolingValve/Openness.commanded", "OPENNESS", "cooling coil valve", subtype="COMMANDED"),
        T("Damper/Openness", "OPENNESS", "mixed air damper", subtype="ACTUAL"),
        T("SupplyFan/RotaryVelocity", "ROTARY_VELOCITY", "supply fan", subtype="ACTUAL"),
        T("SupplyFan/Wattage", "WATTAGE", "supply fan motor"),
        T("SupplyAir/Flow", "FLOW", "fan coil unit discharge (supply) air"),
        T("SupplyAir/HumidityRelative", "HUMIDITY_RELATIVE", "fan coil unit discharge (supply) air"),
        T("OutdoorAir/HumidityRelative", "HUMIDITY_RELATIVE", "outdoor air"),
        T("SupplyAir/Pressure", "PRESSURE", "fan coil unit discharge (supply) air duct"),
        T("SupplyFan/AmperageAC", "AMPERAGE_AC", "supply fan motor"),
    ]
    return write_pair("I_05", "fan_coil_unit", desc, attrs, df, targets,
                      {"dataset": "LBNL Fault Detection and Diagnostics Data Sets, fan coil unit", "url": "https://doi.org/10.25984/1881324",
                       "file": "LBNL_FDD_Data_Sets_FCU.zip / FCU_FaultFree.csv", "licence": "CC-BY-4.0",
                       "documentation": "Inventory of LBNL FDD Data Sets_FCU.pdf (Table 1)", "values": "simulated"})


# =========================================================================== amendment 1: families I_07 .. I_12
# Added after tag amendment-1 under the same rules (verbatim documentation, empty-column rule, rows_for, targets
# chosen by the dataset builder without recording any correspondence). Each family is from a provider not used
# anywhere else in the project (datasets A, B, C, I_01..I_06).
NEWTIME = {"timestamp", "TIMESTAMP", "time", "Date"}


def _attrs(cols, docs, df=None):
    out = []
    for c in cols:
        a = {"name": c}
        if c in docs:
            a["description"], u = docs[c]
            if u:
                a["unit"] = u
        if c in NEWTIME:
            a["datatype"] = "timestamp"
        out.append(a)
    if df is not None:                                   # empty-column rule (as I_04, I_06)
        out = [a for a in out if df[a["name"]].notna().any()]
    return out


# --------------------------------------------------------------------------- I_07 Petrobras 3W offshore oil well
def petrobras_3w():
    ini = (RAW / "3w/3w_dataset.ini").read_text()
    block = ini[ini.index("[PARQUET_FILE_PROPERTIES]"):ini.index("# Common properties of all event types")]
    docs = {}
    for name, text in re.findall(r"^([A-Za-z][\w-]*)\s*=\s*(.+)$", block, flags=re.M):
        m = re.search(r"\[([^\]]*)\]\s*$", text)
        docs[name] = (text.strip(), m.group(1).replace("%%", "%") if m else None)
    # first file (lexicographic) of the first real well in class 0 (normal operation); converted Parquet -> CSV unchanged
    df = pd.read_csv(RAW / "3w/WELL-00001_20170201010207.csv")
    cols = [c for c in df.columns if c not in ("class", "state")]   # labels excluded, as for SKAB
    attrs = _attrs(cols, docs, df)
    desc = ("3W Dataset 2.0.0 (Petrobras), real offshore naturally flowing / gas-lifted oil well WELL-00001, normal "
            "operation, file dataset/0/WELL-00001_20170201010207.parquet (1 Hz). Documentation (dataset.ini, section "
            "PARQUET_FILE_PROPERTIES, verbatim): " + re.sub(r"\s+", " ", block))
    targets = [
        T("Downhole/Pressure", "PRESSURE", "permanent downhole gauge (PDG)"),
        T("Downhole/Temperature", "TEMPERATURE", "permanent downhole gauge (PDG)"),
        T("XmasTree/Pressure", "PRESSURE", "subsea Christmas tree, temperature and pressure transducer (TPT)"),
        T("XmasTree/PressureAbsolute", "PRESSURE_ABSOLUTE", "subsea Christmas tree, temperature and pressure transducer (TPT)"),
        T("XmasTree/Temperature", "TEMPERATURE", "subsea Christmas tree, temperature and pressure transducer (TPT)"),
        T("Annulus/Pressure", "PRESSURE", "well annulus"),
        T("ProductionChoke/Pressure.upstream", "PRESSURE", "production choke (PCK), upstream side"),
        T("ProductionChoke/Temperature.downstream", "TEMPERATURE", "production choke (PCK), downstream side"),
        T("ProductionChoke/Temperature.upstream", "TEMPERATURE", "production choke (PCK), upstream side"),
        T("ProductionChoke/Openness", "OPENNESS", "production choke (PCK)", subtype="ACTUAL"),
        T("GasLiftChoke/Pressure.downstream", "PRESSURE", "gas lift choke (GLCK), downstream side"),
        T("GasLiftChoke/Openness", "OPENNESS", "gas lift choke (GLCK)", subtype="ACTUAL"),
        T("GasLift/Flow", "FLOW", "gas lift injection line"),
        T("ServicePump/Flow", "FLOW", "service pump (SP)"),
    ]
    return write_pair("I_07", "offshore_oil_well", desc, attrs, df, targets,
                      {"dataset": "3W Dataset 2.0.0 (Petrobras)", "url": "https://github.com/petrobras/3W",
                       "file": "dataset/0/WELL-00001_20170201010207.parquet (converted to CSV with pandas/pyarrow, values unchanged)",
                       "licence": "CC-BY-4.0 (data files; code Apache-2.0)", "documentation": "dataset/dataset.ini [PARQUET_FILE_PROPERTIES]"})


# --------------------------------------------------------------------------- I_08 Cranfield multiphase flow facility (PRONTO)
def pronto():
    rep = (RAW / "pronto/report.txt").read_text()
    tab = rep[rep.index("Table 2 Process variables"):rep.index("Alarms, events and changes")]
    raw = (RAW / "pronto/0912Testday4.csv").read_text(encoding="utf-8", errors="replace").splitlines()
    tags = next(csv.reader([raw[1]]))
    labels = next(csv.reader([raw[2]]))
    tags[0] = labels[0]                                  # first column: tag row empty, label row 'TIMESTAMP'
    df = pd.read_csv(io.StringIO("\n".join(raw[3:])), header=None, names=tags)
    # per-column documentation: the file's own label row (verbatim). Table 2 tags do not equal the column names
    # one-to-one (e.g. 'FT305/302', several variables per tag), so Table 2 is given at schema level only.
    docs = {t: (f"file label: '{l.strip()}'" if l.strip() else None, None) for t, l in zip(tags[1:], labels[1:])}
    docs = {k: v for k, v in docs.items() if v[0]}
    attrs = _attrs(tags, docs, df)
    desc = ("PRONTO heterogeneous benchmark, Cranfield University three-phase flow facility, test day 4 (Test10, normal "
            "and slugging conditions), DeltaV process data at 1 Hz, file 0912Testday4.csv (header rows: tag, label). "
            "Documentation (technical report, Table 2, verbatim): " + re.sub(r"\s+", " ", tab))
    targets = [
        T("InletAir/Flow", "FLOW", "air supply to the test section"),
        T("InletAir/Temperature", "TEMPERATURE", "air supply to the test section"),
        T("InletAir/Pressure", "PRESSURE", "air delivery line"),
        T("InletAir/PressureAbsolute", "PRESSURE_ABSOLUTE", "air delivery line"),
        T("InletAirController/Flow.target", "FLOW", "inlet air flow controller 1", subtype="TARGET"),
        T("InletWater/Flow", "FLOW", "water supply to the test section"),
        T("InletWater/Temperature", "TEMPERATURE", "water supply to the test section"),
        T("InletWater/Density", "DENSITY", "water supply to the test section"),
        T("MixingZone/Pressure", "PRESSURE", "mixing zone of the test section"),
        T("Riser/Pressure.top", "PRESSURE", "riser top"),
        T("ThreePhaseSeparator/Pressure", "PRESSURE", "three-phase separator"),
        T("SeparatorAirValve/Openness", "OPENNESS", "air outlet valve of the three-phase separator"),
        T("WaterTank/FillHeight", "FILL_HEIGHT", "water storage tank"),
        T("Coalescer/FillLevel", "FILL_LEVEL", "water coalescer"),
    ]
    return write_pair("I_08", "multiphase_flow_facility", desc, attrs, df, targets,
                      {"dataset": "PRONTO heterogeneous benchmark dataset (Cranfield University / Imperial College)",
                       "url": "https://doi.org/10.5281/zenodo.1341583",
                       "file": "PRONTO benchmark case study.zip / C0 Normal and Slugging conditions/Test10/Process Data/0912Testday4.csv",
                       "licence": "CC-BY-4.0", "documentation": "Multiphase flow facility case study technical report, Table 2"})


# --------------------------------------------------------------------------- I_09 HAI testbed, boiler process P1
def hai_boiler():
    txt = (RAW / "hai/hai_tech.txt").read_text()
    docs = {}
    for m in re.finditer(r"^\s*\d+\s+(P1_\w+)\s+(-?[\d,.]+)\s+(-?[\d,.]+)\s+(\S+)\s+(.+?)(?:\s{2,}|\s*√|$)", txt, flags=re.M):
        name, lo, hi, unit, text = m.groups()
        docs.setdefault(name, (f"{text.strip()} (range {lo} to {hi})", unit))
    df = pd.read_csv(RAW / "hai/train1.csv.gz")
    cols = ["time"] + [c for c in df.columns if c.startswith("P1_")]   # boiler process only; attack labels excluded
    attrs = _attrs(cols, docs, df)
    sec = txt[txt.index("HAI DATA POINTS"):txt.index("HAI DATA POINTS") + 400]
    desc = ("HAI 21.03 (HIL-based augmented ICS security dataset), file hai-21.03/train1.csv.gz, process P1 (boiler: "
            "water treatment and heat exchange, Emerson DCS), 1 Hz. Per-point documentation: HAI technical details, "
            "'HAI data points' table (name, range, unit, description). " + re.sub(r"\s+", " ", sec))
    targets = [
        T("HeatExchanger/Pressure", "PRESSURE", "heat-exchanger outlet"),
        T("HeatExchanger/Pressure.target", "PRESSURE", "heat-exchanger outlet", subtype="TARGET"),
        T("HeatExchanger/PressureAbsolute", "PRESSURE_ABSOLUTE", "heat-exchanger outlet"),
        T("HeatingPump/Pressure", "PRESSURE", "heating water pump supply"),
        T("HeatExchanger/Temperature", "TEMPERATURE", "heat-exchanger outlet"),
        T("HeatExchanger/Temperature.target", "TEMPERATURE", "heat-exchanger outlet", subtype="TARGET"),
        T("HeatingTank/Temperature", "TEMPERATURE", "heating water tank"),
        T("ReturnTank/FillHeight", "FILL_HEIGHT", "return water tank"),
        T("ReturnTank/FillHeight.target", "FILL_HEIGHT", "return water tank", subtype="TARGET"),
        T("ReturnTank/FillLevel", "FILL_LEVEL", "return water tank"),
        T("ReturnTank/Flow.inflow", "FLOW", "return water tank inflow"),
        T("HeatingTank/Flow.outflow", "FLOW", "heating water tank outflow"),
        T("FCV01/Openness", "OPENNESS", "flow control valve FCV01", subtype="ACTUAL"),
        T("FCV01/Openness.commanded", "OPENNESS", "flow control valve FCV01", subtype="COMMANDED"),
        T("LCV01/Openness", "OPENNESS", "level control valve LCV01", subtype="ACTUAL"),
    ]
    return write_pair("I_09", "ics_boiler_process", desc, attrs, df, targets,
                      {"dataset": "HAI dataset 21.03 (National Security Research Institute, Korea)", "url": "https://github.com/icsdataset/hai",
                       "file": "hai-21.03/train1.csv.gz (time + all P1_ columns)",
                       "licence": "README: CC BY-SA 4.0; metadata table: CC BY 4.0 (inconsistent; treated as CC BY-SA 4.0)",
                       "documentation": "hai_dataset_technical_details.pdf, 'HAI data points' table"})


# --------------------------------------------------------------------------- I_10 PreDist district heating substation
def predist():
    docs = {r["column"]: (r["description"], r["unit"]) for r in csv.DictReader(open(RAW / "predist/feature_descriptions.csv", encoding="utf-8"), delimiter=";")}
    df = pd.read_csv(RAW / "predist/substation_1.csv", sep=";")
    attrs = _attrs(list(df.columns), docs, df)
    readme = (RAW / "predist/README.md").read_text()
    fd = readme[readme.index("### Feature description"):readme.index("## Anomalies")]
    desc = ("PreDist dataset (enercity), district heating substation 1 of manufacturer 1, 10-minute operational data, file "
            "manufacturer 1/operational_data/substation_1.csv. Per-feature documentation: feature_descriptions.csv "
            "(description, unit). README naming convention (verbatim): " + re.sub(r"\s+", " ", fd))
    targets = [
        T("Environment/Temperature", "TEMPERATURE", "outdoor air at the substation"),
        T("HeatingCircuit1/Temperature.supply", "TEMPERATURE", "heating circuit 1, secondary-side supply (flow)", subtype="ACTUAL"),
        T("HeatingCircuit1/Temperature.supply.target", "TEMPERATURE", "heating circuit 1, secondary-side supply (flow)", subtype="TARGET"),
        T("HeatingCircuit1/Temperature.return", "TEMPERATURE", "heating circuit 1, primary-side return"),
        T("HotWaterStorage/Temperature.upper", "TEMPERATURE", "domestic hot water storage tank, upper sensor"),
        T("HotWaterStorage/Temperature.lower", "TEMPERATURE", "domestic hot water storage tank, lower sensor"),
        T("DistrictNetwork/Temperature.supply", "TEMPERATURE", "district heating network, primary-side supply"),
        T("DistrictNetwork/Temperature.return", "TEMPERATURE", "district heating network, primary-side return"),
        T("HeatMeter/Flow", "FLOW", "heat meter on the primary side"),
        T("HeatMeter/Wattage", "WATTAGE", "heat meter on the primary side"),
        T("HeatMeter/VolumeFluid", "VOLUME_FLUID", "heat meter on the primary side (accumulated volume)"),
        T("HeatMeter/ElectricalEnergy", "ELECTRICAL_ENERGY", "heat meter on the primary side"),
        T("HotWaterCirculation/Temperature", "TEMPERATURE", "domestic hot water circulation line"),
    ]
    return write_pair("I_10", "district_heating_substation", desc, attrs, df, targets,
                      {"dataset": "PreDist dataset (enercity / Fraunhofer IEE)", "url": "https://doi.org/10.5281/zenodo.17522255",
                       "file": "predist_dataset.zip / manufacturer 1/operational_data/substation_1.csv (lowest substation ID)",
                       "licence": "CC-BY-4.0", "documentation": "manufacturer 1/feature_descriptions.csv, README.md"})


# --------------------------------------------------------------------------- I_11 CFAA large machining centre (SINUMERIK 840D sl)
def cfaa_machine_tool():
    rec = json.loads((RAW / "cfaa_machine_tool/zenodo_record.json").read_text())
    d = rec["metadata"]["description"]
    d = re.sub(r"<br ?/?>|</p>|</li>", "\n", d).replace("&deg;", "°").replace("&micro;", "µ").replace("&rsquo;", "'").replace("&nbsp;", " ")
    d = re.sub(r"<[^>]+>", "", d)
    cnc = d[d.index("CNC Internal Variable Dataset"):]
    df = pd.read_excel(RAW / "cfaa_machine_tool/CNCVariables6to8November2024.xlsx")
    docs = {}                                            # pattern documentation '[Axis]Name (unit): text', applied verbatim
    for name, unit, text in re.findall(r"\[Axis\](\w+) \(([^)]*)\): ([^\n]+)", cnc):
        for c in df.columns:
            if re.fullmatch(r"(?:[XYZAC]Axis|SPAxis)" + name, c):
                docs[c] = (f"[Axis]{name}: {text.strip()}", unit)
    for name, unit, text in re.findall(r"^\s*(\w+) \(([^)]*)\): ([^\n]+)", cnc, flags=re.M):
        if name in df.columns:
            docs[name] = (text.strip(), unit)
    m = re.search(r"SpindleOverride and PathFeedrateOverride \(([^)]*)\): ([^\n]+)", cnc)
    if m:
        for c in ("SpindleOverride", "PathFeedrateOverride"):
            docs[c] = (m.group(2).strip(), m.group(1))
    attrs = _attrs(list(df.columns), docs, df)
    desc = ("Large machining centre (RLLLR, SINUMERIK 840D sl) at CFAA, UPV/EHU, axes heating tests 6-8 November 2024, "
            "internal CNC variables at 1 Hz, file CNCVariables6to8November2024.xlsx. Documentation (record description, "
            "verbatim): " + re.sub(r"\s+", " ", cnc)[:3000])
    targets = [
        T("Xaxis/Position", "POSITION", "linear axis X", subtype="ACTUAL"),
        T("Yaxis/Position", "POSITION", "linear axis Y", subtype="ACTUAL"),
        T("Zaxis/Position.commanded", "POSITION", "linear axis Z", subtype="COMMANDED"),
        T("Aaxis/Angle", "ANGLE", "rotary axis A (tilting head)", subtype="ACTUAL"),
        T("Caxis/Angle", "ANGLE", "rotary axis C (rotary table)", subtype="ACTUAL"),
        T("Xaxis/AxisFeedrate", "AXIS_FEEDRATE", "linear axis X", subtype="ACTUAL"),
        T("Caxis/RotaryVelocity", "ROTARY_VELOCITY", "rotary axis C (rotary table)", subtype="ACTUAL"),
        T("Spindle/RotaryVelocity", "ROTARY_VELOCITY", "main spindle (milling head)", subtype="ACTUAL"),
        T("Path/PathFeedrate", "PATH_FEEDRATE", "controller path", subtype="ACTUAL"),
        T("Spindle/Load", "LOAD", "main spindle drive"),
        T("Xaxis/Load", "LOAD", "linear axis X drive"),
        T("Spindle/Wattage", "WATTAGE", "main spindle drive"),
        T("Xaxis/AmperageAC", "AMPERAGE_AC", "linear axis X motor"),
        T("Spindle/Temperature", "TEMPERATURE", "main spindle motor"),
        T("Xaxis/Temperature", "TEMPERATURE", "linear axis X motor"),
        T("Spindle/Torque", "TORQUE", "main spindle"),
        T("Zaxis/Temperature.max", "TEMPERATURE", "linear axis Z motor", statistic="MAXIMUM"),
    ]
    return write_pair("I_11", "machining_centre_cnc", desc, attrs, df, targets,
                      {"dataset": "Large scale machine tool axes heating data (CFAA, UPV/EHU)", "url": "https://doi.org/10.5281/zenodo.16579804",
                       "file": "CNCVariables6to8November2024.xlsx", "licence": "CC-BY-4.0",
                       "documentation": "Zenodo record description (CNC Internal Variable Dataset section)"})


# --------------------------------------------------------------------------- I_12 Soliterm solar process heat plant (Izmir)
def soliterm():
    meta = json.loads((RAW / "soliterm/Izmir__parameters.json").read_text())
    docs = {k: (v.get("description"), v.get("unit")) for k, v in meta["data_channels"].items()}
    df = pd.read_csv(RAW / "soliterm/data_edited.csv", sep=";", encoding="utf-8-sig")
    attrs = _attrs(list(df.columns), docs, df)
    gi = meta["general_information"]
    desc = ("Izmir solar process heat plant (Soliterm Group), parabolic trough collector field (3087 m2 aperture, water) "
            "with an absorption chiller, hourly operational data Sep 2021 - Sep 2022 (winter excluded), file "
            "data_edited.csv. Documentation (Izmir__parameters.json, verbatim): " + gi["purpose"] + " " + gi["unit_strings_info"])
    targets = [
        T("SolarField/Temperature.inlet", "TEMPERATURE", "collector field inlet (heat transfer fluid)"),
        T("SolarField/Temperature.outlet", "TEMPERATURE", "collector field outlet (heat transfer fluid)"),
        T("SolarField/Temperature.max", "TEMPERATURE", "collector field outlet (heat transfer fluid)", statistic="MAXIMUM"),
        T("SolarField/Flow", "FLOW", "collector field circulation pump"),
        T("SolarField/Wattage", "WATTAGE", "collector field (output)"),
        T("Chiller/Wattage", "WATTAGE", "absorption chiller (cooling output)"),
        T("SolarField/Pressure", "PRESSURE", "collector field circulation loop"),
        T("SolarField/ElectricalEnergy", "ELECTRICAL_ENERGY", "collector field (output)"),
        T("Pump/AmperageAC", "AMPERAGE_AC", "collector field circulation pump motor"),
    ]
    return write_pair("I_12", "solar_process_heat_plant", desc, attrs, df, targets,
                      {"dataset": "Monitoring data from a large-scale parabolic trough collector solar plant for industrial process heat (Soliterm Group)",
                       "url": "https://doi.org/10.5281/zenodo.18798441", "file": "data_edited.csv", "licence": "CC-BY-SA-4.0",
                       "documentation": "Izmir__parameters.json (data_channels)"})


if __name__ == "__main__":
    tot = 0
    for f in [skab, cira, kelmarsh_turbine, kelmarsh_grid, lbnl_fcu, kelmarsh_pmu,
              petrobras_3w, pronto, hai_boiler, predist, cfaa_machine_tool, soliterm]:
        n_t, n_s = f()
        tot += n_t
        print(f"{f.__name__}: {n_t} targets, {n_s} source columns")
    print("total decisions per proposer and model:", tot)
