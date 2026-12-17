"""Build Dataset B: authentic public industrial source schemas -> MTConnect target models.

Source-side metadata (names, descriptions, documented units, datatypes, structure) are
copied from the official dataset documentation (UCI dataset pages / NASA C-MAPSS paper),
including documentation defects (e.g. 'milibar', '0C', torque documented in kN).
Target-side elements are authentic MTConnect 2.7 DataItem types with their standard units
and definitions. Which MTConnect elements form each target model was chosen by the
annotator (researcher-constructed device models); see research/GROUND_TRUTH_PROTOCOL.md.

Reference annotations (hidden from all methods) are stored separately in
data/ground_truth/dataset_b_gold.json.
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data/raw"
OUT_S = ROOT / "data/processed/dataset_b"
OUT_G = ROOT / "data/ground_truth"
RNG = np.random.default_rng(20261215)
N_INST = 25

MTC = {r["type"]: r for r in csv.DictReader(open(ROOT / "data/processed/mtconnect_sample_types.csv"))}
_xsd = (RAW / "mtconnect/MTConnectDevices_2.7.xsd").read_text()
EVT = dict((m.group(1), " ".join(m.group(2).split())) for m in re.finditer(
    r"<xs:enumeration value='([A-Z0-9_]+)'>\s*<xs:annotation>\s*<xs:documentation>(.*?)</xs:documentation>", _xsd, re.S))


def T(name, component, typ, statistic=None, subtype=None, note=""):
    """MTConnect target element with standard unit and definition."""
    if typ == "TIMESTAMP":
        return dict(name=name, category="OBSERVATION_ATTRIBUTE", type="TIMESTAMP", datatype="timestamp",
                    description=f"MTConnect observation timestamp: 'The time the event occurred or recorded' (UTC). Component: {component}. {note}".strip())
    if typ in MTC:
        d = dict(name=name, category="SAMPLE", type=typ, unit=MTC[typ]["units"], datatype="float",
                 description=f"MTConnect {typ}: {MTC[typ]['definition']} Component: {component}. {note}".strip())
    else:
        d = dict(name=name, category="EVENT", type=typ, datatype="string",
                 description=f"MTConnect {typ}: {EVT.get(typ, '')} Component: {component}. {note}".strip())
    if statistic:
        d["statistic"] = statistic
        d["description"] += f" Statistic: {statistic} over the reporting interval."
    if subtype:
        d["subtype"] = subtype
        d["description"] += f" subType: {subtype}."
    return d


def G(sources, src_unit=None, reduce=None, status="documented", tags=(), why="", ops=None):
    """Reference annotation. sources=[] means the correct decision is 'no match'."""
    return dict(sources=list(sources), src_unit=src_unit, reduce=reduce, status=status, tags=list(tags),
                rationale=why, ops=ops)


def fmt(v):
    if isinstance(v, (np.floating, float)):
        return float(round(float(v), 6))
    if isinstance(v, (np.integer,)):
        return int(v)
    return v


# ------------------------------------------------------------------ family specs
def fam_ai4i():
    df = pd.read_csv(RAW / "uci/uci_601.csv", encoding="utf-8-sig")
    src = [
        dict(name="UID", datatype="integer", description="unique identifier ranging from 1 to 10000", col="UID"),
        dict(name="Product ID", datatype="string", description="consisting of a letter L, M, or H for low (50% of all products), medium (30%) and high (20%) as product quality variants and a variant-specific serial number", col="Product ID"),
        dict(name="Type", datatype="string", description="product quality variant (L, M or H)", col="Type"),
        dict(name="Air temperature", datatype="float", unit="K", description="generated using a random walk process later normalized to a standard deviation of 2 K around 300 K", col="Air temperature"),
        dict(name="Process temperature", datatype="float", unit="K", description="generated using a random walk process normalized to a standard deviation of 1 K, added to the air temperature plus 10 K", col="Process temperature"),
        dict(name="Rotational speed", datatype="integer", unit="rpm", description="calculated from a power of 2860 W, overlaid with a normally distributed noise", col="Rotational speed"),
        dict(name="Torque", datatype="float", unit="Nm", description="torque values are normally distributed around 40 Nm with a sigma of 10 Nm and no negative values", col="Torque"),
        dict(name="Tool wear", datatype="integer", unit="min", description="The quality variants H/M/L add 5/3/2 minutes of tool wear to the used tool in the process", col="Tool wear"),
        dict(name="Machine failure", datatype="integer", description="label that indicates whether the machine has failed in this particular datapoint for any of the failure modes", col="Machine failure"),
        dict(name="TWF", datatype="integer", description="tool wear failure", col="TWF"),
        dict(name="HDF", datatype="integer", description="heat dissipation failure", col="HDF"),
    ]
    tgt = [
        (T("Environment/Temperature", "Environment (ambient air around the machine)", "TEMPERATURE"),
         G(["Air temperature"], "kelvin", tags=["offset_conversion"], why="UCI docs: air temperature [K]; MTConnect TEMPERATURE in CELSIUS")),
        (T("Process/Temperature", "Process zone of the machining operation", "TEMPERATURE"),
         G(["Process temperature"], "kelvin", tags=["offset_conversion"], why="process temperature [K]")),
        (T("Spindle/RotaryVelocity", "Spindle", "ROTARY_VELOCITY", subtype="ACTUAL"),
         G(["Rotational speed"], "revolution/minute", tags=["identity"], why="rotational speed [rpm]")),
        (T("Spindle/Torque", "Spindle", "TORQUE"),
         G(["Torque"], "N*m", tags=["ambiguous_unit_symbol"], why="torque [Nm] = newton-metre (not nanometre)")),
        (T("Tool/AccumulatedTime", "Cutting tool (accumulated cutting time of the tool in use)", "ACCUMULATED_TIME"),
         G(["Tool wear"], "minute", status="inferred", tags=["scale_conversion"], why="tool wear expressed as minutes of use; MTConnect ACCUMULATED_TIME in SECOND")),
        (T("Part/PartUniqueId", "Part being produced", "PART_UNIQUE_ID", subtype="SERIAL_NUMBER"),
         G(["Product ID"], status="inferred", tags=["identifier_semantics"], why="variant-specific serial number identifies the individual product; UID is a row index")),
        (T("Part/PartKindId", "Part being produced", "PART_KIND_ID"),
         G(["Type"], status="ambiguous", tags=["identifier_semantics"], why="quality variant L/M/H is a class of products; whether this is a part kind is interpretive")),
        (T("Device/Timestamp", "Machine", "TIMESTAMP"),
         G([], status="documented", tags=["valid_non_match", "temporal"], why="no time column; UID is a row index")),
        (T("Spindle/Wattage", "Spindle drive", "WATTAGE"),
         G([], tags=["valid_non_match"], why="power (2860 W) is mentioned in documentation only; no power column")),
        (T("Device/DeviceUuid", "Machine", "DEVICE_UUID"),
         G([], tags=["valid_non_match", "identifier_semantics"], why="no equipment identifier; UID is a local row index")),
    ]
    schema_desc = "AI4I 2020 Predictive Maintenance Dataset (UCI id 601): synthetic dataset that reflects real predictive maintenance data of a milling machine; 10 000 data points."
    return "ai4i", schema_desc, df, src, tgt


def fam_hydraulic():
    def load(f, n=None):
        p = RAW / f"uci/hydraulic/{f}"
        return np.loadtxt(p, delimiter="\t", max_rows=n)
    arrs = {"PS1": load("PS1_head20.txt"), "PS2": load("PS2_head20.txt"), "EPS1": load("EPS1_head20.txt"),
            "FS1": load("FS1.txt", 20), "FS2": load("FS2_head20.txt"), "TS1": load("TS1.txt", 20), "TS2": load("TS2_head20.txt"),
            "VS1": load("VS1.txt", 20), "CE": load("CE.txt", 20), "CP": load("CP.txt", 20), "SE": load("SE.txt", 20)}
    df = pd.DataFrame({k: list(v) for k, v in arrs.items()})
    L = {"PS1": 6000, "PS2": 6000, "EPS1": 6000, "FS1": 600, "FS2": 600, "TS1": 60, "TS2": 60, "VS1": 60, "CE": 60, "CP": 60, "SE": 60}
    meta = {"PS1": ("Pressure", "bar", "100 Hz"), "PS2": ("Pressure", "bar", "100 Hz"), "EPS1": ("Motor power", "W", "100 Hz"),
            "FS1": ("Volume flow", "l/min", "10 Hz"), "FS2": ("Volume flow", "l/min", "10 Hz"), "TS1": ("Temperature", "°C", "1 Hz"),
            "TS2": ("Temperature", "°C", "1 Hz"), "VS1": ("Vibration", "mm/s", "1 Hz"), "CE": ("Cooling efficiency (virtual)", "%", "1 Hz"),
            "CP": ("Cooling power (virtual)", "kW", "1 Hz"), "SE": ("Efficiency factor", "%", "1 Hz")}
    src = [dict(name=k, datatype="float", unit=u, structure=f"array[{L[k]}]",
                description=f"{q}; sampling rate {r}; one row per 60 s load cycle, {L[k]} values per cycle", col=k)
           for k, (q, u, r) in meta.items()]
    tgt = [
        (T("PumpMotor/Wattage.avg", "Main pump electric motor", "WATTAGE", statistic="AVERAGE"),
         G(["EPS1"], "W", reduce="mean", tags=["cardinality", "aggregation"], why="EPS1 motor power W, 6000 values per cycle")),
        (T("Hydraulic/Flow.avg", "Hydraulic circuit volume flow", "FLOW", statistic="AVERAGE"),
         G(["FS1", "FS2"], "L/min", reduce="mean", status="inferred", tags=["cardinality", "scale_conversion"], why="FS1/FS2 volume flow l/min; sensor location not documented, either accepted")),
        (T("Hydraulic/Temperature.avg", "Hydraulic oil", "TEMPERATURE", statistic="AVERAGE"),
         G(["TS1", "TS2"], "degC", reduce="mean", status="inferred", tags=["cardinality", "aggregation"], why="TS1-TS4 temperature °C; location not documented")),
        (T("Cooler/Wattage.avg", "Cooler", "WATTAGE", statistic="AVERAGE"),
         G(["CP"], "kW", reduce="mean", tags=["cardinality", "scale_conversion"], why="CP cooling power kW")),
        (T("Hydraulic/Pressure.avg", "Hydraulic working circuit", "PRESSURE", statistic="AVERAGE"),
         G(["PS1", "PS2"], "bar", reduce="mean", status="ambiguous", tags=["pressure_reference", "cardinality"], why="pressure bar; gauge vs absolute not documented")),
        (T("Device/Timestamp", "Hydraulic test rig", "TIMESTAMP"),
         G([], tags=["valid_non_match", "temporal"], why="no time column; rows are cycles")),
    ]
    schema_desc = "Condition monitoring of hydraulic systems (UCI id 447): raw process sensor data of a hydraulic test rig; rows are 60-second load cycles, columns are data points within a cycle."
    return "hydraulic", schema_desc, df, src, tgt


def fam_ccpp():
    df = pd.read_csv(RAW / "uci/uci_294.csv")
    src = [dict(name="AT", datatype="float", unit="C", description="Temperature (T) in the range 1.81°C and 37.11°C", col="AT"),
           dict(name="V", datatype="float", unit="cm Hg", description="Exhaust Vacuum (V) in teh range 25.36-81.56 cm Hg", col="V"),
           dict(name="AP", datatype="float", unit="milibar", description="Ambient Pressure (AP) in the range 992.89-1033.30 milibar", col="AP"),
           dict(name="RH", datatype="float", unit="%", description="Relative Humidity (RH) in the range 25.56% to 100.16%", col="RH"),
           dict(name="PE", datatype="float", unit="MW", description="Net hourly electrical energy output (EP) 420.26-495.76 MW", col="PE")]
    tgt = [
        (T("Environment/Temperature.avg", "Plant environment (ambient air)", "TEMPERATURE", statistic="AVERAGE"),
         G(["AT"], "degC", tags=["ambiguous_unit_symbol", "aggregation"], why="hourly average ambient temperature °C")),
        (T("Environment/Temperature", "Plant environment (ambient air)", "TEMPERATURE"),
         G([], tags=["aggregation", "valid_non_match"], why="only hourly averages available; no instantaneous value")),
        (T("Environment/PressureAbsolute.avg", "Plant environment (ambient air)", "PRESSURE_ABSOLUTE", statistic="AVERAGE"),
         G(["AP"], "mbar", tags=["pressure_reference", "scale_conversion", "unit_spelling"], why="ambient (barometric) pressure is absolute; documented as 'milibar'")),
        (T("Environment/Pressure.avg", "Plant environment (ambient air)", "PRESSURE", statistic="AVERAGE"),
         G([], tags=["pressure_reference", "valid_non_match"], why="ambient pressure is absolute, not gauge")),
        (T("Environment/HumidityRelative.avg", "Plant environment (ambient air)", "HUMIDITY_RELATIVE", statistic="AVERAGE"),
         G(["RH"], "percent", tags=["identity", "aggregation"], why="relative humidity %")),
        (T("SteamTurbine/Pressure.avg", "Steam turbine exhaust (condenser)", "PRESSURE", statistic="AVERAGE"),
         G(["V"], "cmHg", status="ambiguous", tags=["pressure_reference"], why="exhaust vacuum in cm Hg; vacuum magnitude vs gauge sign convention undocumented",
           ops=[{"op": "linear", "scale": -1333.22387415, "offset": 0.0}])),
        (T("Generator/Wattage.avg", "Plant electrical output", "WATTAGE", statistic="AVERAGE"),
         G(["PE"], "MW", tags=["scale_conversion", "aggregation"], why="net hourly electrical output documented in MW (power)")),
        (T("Generator/ElectricalEnergy", "Plant electrical output", "ELECTRICAL_ENERGY"),
         G([], status="ambiguous", tags=["dimension", "valid_non_match"], why="documented unit MW is power; energy would require the integration interval")),
    ]
    schema_desc = "Combined Cycle Power Plant (UCI id 294): 9568 data points collected over 6 years with full load. Features consist of hourly average ambient variables; the averages are taken from various sensors that record the ambient variables every second."
    return "ccpp", schema_desc, df, src, tgt


def fam_gasturbine():
    df = pd.read_csv(RAW / "uci/uci_551.csv")
    rows = [("year", "integer", None, "year of the measurement (dates are not given in the instances)"),
            ("AT", "float", "C", "Ambient temperature (AT)"), ("AP", "float", "mbar", "Ambient pressure (AP)"),
            ("AH", "float", "%", "Ambient humidity (AH)"), ("AFDP", "float", "mbar", "Air filter difference pressure (AFDP)"),
            ("GTEP", "float", "mbar", "Gas turbine exhaust pressure (GTEP)"), ("TIT", "float", "C", "Turbine inlet temperature (TIT)"),
            ("TAT", "float", "C", "Turbine after temperature (TAT)"), ("TEY", "float", "MWH", "Turbine energy yield (TEY)"),
            ("CDP", "float", "mbar", "Compressor discharge pressure (CDP)"), ("CO", "float", "mg/m3", "Carbon monoxide (CO)"),
            ("NOX", "float", "mg/m3", "Nitrogen oxides (NOx)")]
    src = [dict(name=n, datatype=d, unit=u, description=ds, col=n) for n, d, u, ds in rows]
    tgt = [
        (T("Environment/Temperature.avg", "Ambient air", "TEMPERATURE", statistic="AVERAGE"),
         G(["AT"], "degC", status="inferred", tags=["ambiguous_unit_symbol", "aggregation"], why="hourly aggregated (average or sum) ambient temperature °C")),
        (T("Environment/PressureAbsolute.avg", "Ambient air", "PRESSURE_ABSOLUTE", statistic="AVERAGE"),
         G(["AP"], "mbar", status="inferred", tags=["pressure_reference", "scale_conversion"], why="ambient pressure is absolute; mbar->Pa")),
        (T("Environment/HumidityRelative.avg", "Ambient air", "HUMIDITY_RELATIVE", statistic="AVERAGE"),
         G(["AH"], "percent", status="inferred", tags=["identity"], why="ambient humidity in % is relative humidity")),
        (T("Turbine/Temperature.inlet.avg", "Gas turbine inlet", "TEMPERATURE", statistic="AVERAGE"),
         G(["TIT"], "degC", status="inferred", tags=["ambiguous_unit_symbol"], why="turbine inlet temperature °C")),
        (T("Turbine/Temperature.exhaust.avg", "Gas turbine exhaust (after turbine)", "TEMPERATURE", statistic="AVERAGE"),
         G(["TAT"], "degC", status="inferred", tags=["ambiguous_unit_symbol"], why="turbine after temperature °C")),
        (T("Turbine/Pressure.exhaust.avg", "Gas turbine exhaust", "PRESSURE", statistic="AVERAGE"),
         G(["GTEP"], "mbar", status="ambiguous", tags=["pressure_reference", "scale_conversion"], why="exhaust pressure mbar; reference undocumented (17.7-40.7 mbar suggests gauge)")),
        (T("Compressor/Pressure.discharge.avg", "Compressor discharge", "PRESSURE", statistic="AVERAGE"),
         G(["CDP"], "mbar", status="ambiguous", tags=["pressure_reference", "documentation_defect"], why="documented mbar but values 9.85-15.16 indicate bar; reference undocumented")),
        (T("Turbine/ElectricalEnergy", "Gas turbine generator", "ELECTRICAL_ENERGY"),
         G(["TEY"], "MW*h", status="inferred", tags=["scale_conversion"], why="turbine energy yield MWh per hour; MTConnect WATT_SECOND")),
        (T("Exhaust/Concentration", "Flue gas (CO)", "CONCENTRATION"),
         G([], tags=["dimension", "valid_non_match"], why="CO in mg/m3 (mass concentration) cannot populate CONCENTRATION in PERCENT without gas density")),
        (T("Device/Timestamp", "Gas turbine", "TIMESTAMP"),
         G([], tags=["valid_non_match", "temporal"], why="only the year is given; not an observation timestamp")),
    ]
    schema_desc = "Gas Turbine CO and NOx Emission Data Set (UCI id 551): 36733 instances of 11 sensor measures aggregated over one hour (by means of average or sum) from a gas turbine. Dates are not given in the instances."
    return "gasturbine", schema_desc, df, src, tgt


def fam_naval():
    cols = ["lp", "v", "GTT", "GTn", "GGn", "Ts", "Tp", "T48", "T1", "T2", "P48", "P1", "P2", "Pexh", "TIC", "mf", "kMc", "kMt"]
    df = pd.read_csv(RAW / "uci/naval/data.txt", sep=r"\s+", header=None, names=cols)
    docs = [("lp", "Lever position (lp)", "[ ]"), ("v", "Ship speed (v)", "knots"), ("GTT", "Gas Turbine shaft torque (GTT)", "kN m"),
            ("GTn", "Gas Turbine rate of revolutions (GTn)", "rpm"), ("GGn", "Gas Generator rate of revolutions (GGn)", "rpm"),
            ("Ts", "Starboard Propeller Torque (Ts)", "kN"), ("Tp", "Port Propeller Torque (Tp)", "kN"),
            ("T48", "HP Turbine exit temperature (T48)", "C"), ("T1", "GT Compressor inlet air temperature (T1)", "C"),
            ("T2", "GT Compressor outlet air temperature (T2)", "C"), ("P48", "HP Turbine exit pressure (P48)", "bar"),
            ("P1", "GT Compressor inlet air pressure (P1)", "bar"), ("P2", "GT Compressor outlet air pressure (P2)", "bar"),
            ("Pexh", "Gas Turbine exhaust gas pressure (Pexh)", "bar"), ("TIC", "Turbine Injecton Control (TIC)", "%"),
            ("mf", "Fuel flow (mf)", "kg/s"), ("kMc", "GT Compressor decay state coefficient", None), ("kMt", "GT Turbine decay state coefficient", None)]
    src = [dict(name=n, datatype="float", unit=u, description=d + " - gas turbine measure at steady state", col=n) for n, d, u in docs]
    tgt = [
        (T("GasTurbine/Torque", "Gas turbine output shaft", "TORQUE"),
         G(["GTT"], "kN*m", tags=["scale_conversion"], why="GT shaft torque kN m -> N m")),
        (T("GasTurbine/RotaryVelocity", "Gas turbine (power turbine shaft)", "ROTARY_VELOCITY", subtype="ACTUAL"),
         G(["GTn"], "revolution/minute", tags=["identity"], why="GT rate of revolutions rpm")),
        (T("GasGenerator/RotaryVelocity", "Gas generator shaft", "ROTARY_VELOCITY", subtype="ACTUAL"),
         G(["GGn"], "revolution/minute", tags=["identity"], why="gas generator rate of revolutions rpm")),
        (T("StarboardPropeller/Torque", "Starboard propeller shaft", "TORQUE"),
         G(["Ts"], "kN*m", status="ambiguous", tags=["dimension", "documentation_defect"], why="propeller torque documented in kN (a force unit); intended unit presumably kN m")),
        (T("HPTurbine/Temperature.exit", "High-pressure turbine exit", "TEMPERATURE"),
         G(["T48"], "degC", tags=["ambiguous_unit_symbol"], why="HP turbine exit temperature C")),
        (T("Compressor/Temperature.inlet", "Compressor inlet air", "TEMPERATURE"),
         G(["T1"], "degC", tags=["ambiguous_unit_symbol"], why="compressor inlet air temperature C")),
        (T("Compressor/Temperature.outlet", "Compressor outlet air", "TEMPERATURE"),
         G(["T2"], "degC", tags=["ambiguous_unit_symbol"], why="compressor outlet air temperature C")),
        (T("Compressor/PressureAbsolute.inlet", "Compressor inlet air", "PRESSURE_ABSOLUTE"),
         G(["P1"], "bar", status="inferred", tags=["pressure_reference", "scale_conversion"], why="inlet pressure 0.998 bar = atmospheric, hence absolute (inferred from values, undocumented)")),
        (T("Fuel/Flow", "Fuel supply", "FLOW"),
         G([], tags=["dimension", "valid_non_match"], why="fuel flow is a mass flow (kg/s); MTConnect FLOW is volumetric (L/s); density unknown")),
    ]
    schema_desc = "Condition Based Maintenance of Naval Propulsion Plants (UCI id 316): numerical simulator of a frigate gas-turbine propulsion plant; 16-feature vector containing the GT measures at steady state."
    return "naval", schema_desc, df, src, tgt


def fam_metropt():
    df = pd.read_csv(RAW / "uci/metropt3/metropt3_head300.csv")
    df = df.rename(columns={df.columns[0]: "index"})
    docs = [("index", "integer", None, "index of data"), ("timestamp", "timestamp", None, "date time"),
            ("TP2", "float", "bar", "the measure of the pressure on the compressor"),
            ("TP3", "float", "bar", "the measure of the pressure generated at the pneumatic panel"),
            ("H1", "float", "bar", "the measure of the pressure generated due to pressure drop when the discharge of the cyclonic separator filter occurs"),
            ("DV_pressure", "float", "bar", "the measure of the pressure drop generated when the towers discharge air dryers; a zero reading indicates that the compressor is operating under load"),
            ("Reservoirs", "float", "bar", "the measure of the downstream pressure of the reservoirs, which should be close to the pneumatic panel pressure (TP3)"),
            ("Oil_temperature", "float", "0C", "the measure of the oil temperature on the compressor"),
            ("Motor_current", "float", "A", "the measure of the current of one phase of the three-phase motor; values close to 0A when it turns off, 4A when working offloaded, 7A under load, 9A when it starts"),
            ("COMP", "float", None, "the electrical signal of the air intake valve on the compressor; active when there is no air intake"),
            ("DV_eletric", "float", None, "the electrical signal that controls the compressor outlet valve"),
            ("Towers", "float", None, "the signal that defines the tower responsible for drying the air"),
            ("MPG", "float", None, "the electrical signal responsible for starting the compressor under load when the pressure in the air production unit (APU) falls below 8.2 bar"),
            ("Oil_level", "float", None, "the electrical signal of the oil level detector")]
    src = [dict(name=n, datatype=d, unit=u, description=ds, col=n) for n, d, u, ds in docs]
    tgt = [
        (T("Device/Timestamp", "Air production unit (APU) of a metro train", "TIMESTAMP"),
         G(["timestamp"], status="inferred", tags=["temporal"], why="date time of the 0.1 Hz readings")),
        (T("Compressor/Pressure", "Air compressor", "PRESSURE"),
         G(["TP2"], "bar", status="inferred", tags=["pressure_reference", "scale_conversion"], why="negative readings (-0.012 bar) imply gauge pressure")),
        (T("PneumaticPanel/Pressure", "Pneumatic panel", "PRESSURE"),
         G(["TP3"], "bar", status="ambiguous", tags=["pressure_reference", "scale_conversion"], why="reference undocumented; ~9 bar typical gauge operating pressure")),
        (T("Reservoir/Pressure", "Air reservoirs (downstream)", "PRESSURE"),
         G(["Reservoirs"], "bar", status="ambiguous", tags=["pressure_reference", "scale_conversion"], why="reference undocumented")),
        (T("Reservoir/PressureAbsolute", "Air reservoirs (downstream)", "PRESSURE_ABSOLUTE"),
         G([], status="inferred", tags=["pressure_reference", "valid_non_match"], why="compressor-side readings are gauge (negative values on TP2)")),
        (T("CompressorMotor/AmperageAC", "Compressor three-phase motor", "AMPERAGE_AC"),
         G(["Motor_current"], "A", tags=["identity"], why="current of one phase of the three-phase motor (A)")),
        (T("CompressorMotor/VoltageAC", "Compressor three-phase motor", "VOLTAGE_AC"),
         G([], tags=["dimension", "valid_non_match"], why="no voltage measured")),
        (T("Compressor/Temperature.oil", "Compressor oil", "TEMPERATURE"),
         G(["Oil_temperature"], "degC", tags=["unit_spelling"], why="oil temperature documented with unit '0C' (degree Celsius)")),
        (T("Device/DeviceUuid", "Air production unit", "DEVICE_UUID"),
         G([], tags=["identifier_semantics", "valid_non_match"], why="'index' is a row index, not an equipment identifier")),
    ]
    schema_desc = "MetroPT-3 Dataset (UCI id 791): readings from the air production unit (APU) of a metro train compressor, collected at 0.1 Hz from February to August 2020; 7 analogue and 8 digital sensors."
    return "metropt3", schema_desc, df, src, tgt


def fam_steel():
    df = pd.read_csv(RAW / "uci/uci_851.csv", encoding="utf-8-sig")
    docs = [("date", "timestamp", None, "date"), ("Usage_kWh", "float", "kWh", "Industry Energy Consumption"),
            ("Lagging_Current_Reactive.Power_kVarh", "float", "kVarh", "Lagging Current reactive power"),
            ("Leading_Current_Reactive_Power_kVarh", "float", "kVarh", "Leading Current reactive power"),
            ("CO2(tCO2)", "float", "ppm", "tCO2(CO2)"),
            ("Lagging_Current_Power_Factor", "float", "%", "Lagging Current power factor"),
            ("Leading_Current_Power_Factor", "float", "%", "Leading Current Power factor"),
            ("NSM", "integer", "s", "Number of Seconds from midnight"),
            ("WeekStatus", "string", None, "Weekend (0) or a Weekday(1)"), ("Day_of_week", "string", None, "Sunday, Monday, ..., Saturday"),
            ("Load_Type", "string", None, "Light Load, Medium Load, Maximum Load")]
    src = [dict(name=n, datatype=d, unit=u, description=ds, col=n) for n, d, u, ds in docs]
    tgt = [
        (T("Plant/Timestamp", "Steel plant electrical supply", "TIMESTAMP"),
         G(["date"], status="inferred", tags=["temporal"], why="date-time of each 15-minute record")),
        (T("Plant/ElectricalEnergy", "Steel plant electrical supply", "ELECTRICAL_ENERGY"),
         G(["Usage_kWh"], "kW*h", tags=["scale_conversion"], why="energy consumption kWh -> W s")),
        (T("Plant/PowerFactor.lagging", "Steel plant electrical supply (lagging/inductive current)", "POWER_FACTOR"),
         G(["Lagging_Current_Power_Factor"], "percent", tags=["identity"], why="lagging current power factor %")),
        (T("Plant/VoltAmpereReactive", "Steel plant electrical supply", "VOLT_AMPERE_REACTIVE"),
         G([], tags=["dimension", "valid_non_match"], why="only reactive energy (kVarh) is given, not reactive power (var)")),
        (T("Plant/Wattage", "Steel plant electrical supply", "WATTAGE"),
         G([], tags=["dimension", "valid_non_match"], why="only interval energy (kWh) is given, not power")),
        (T("Plant/ProcessTimer", "Steel plant", "PROCESS_TIMER"),
         G([], status="inferred", tags=["temporal", "valid_non_match"], why="NSM is time of day, not accumulated process time")),
    ]
    schema_desc = "Steel Industry Energy Consumption (UCI id 851): electricity consumption of DAEWOO Steel Co. Ltd (Gwangyang, South Korea) recorded in 15-minute intervals."
    return "steel", schema_desc, df, src, tgt


def fam_cmapss():
    names = ["unit", "time", "os1", "os2", "os3"] + [f"s{i}" for i in range(1, 22)]
    df = pd.read_csv(RAW / "cmapss/train_FD001.txt", sep=r"\s+", header=None, names=names)
    tab = [("T2", "Total temperature at fan inlet", "°R"), ("T24", "Total temperature at LPC outlet", "°R"),
           ("T30", "Total temperature at HPC outlet", "°R"), ("T50", "Total temperature at LPT outlet", "°R"),
           ("P2", "Pressure at fan inlet", "psia"), ("P15", "Total pressure in bypass-duct", "psia"),
           ("P30", "Total pressure at HPC outlet", "psia"), ("Nf", "Physical fan speed", "rpm"), ("Nc", "Physical core speed", "rpm"),
           ("epr", "Engine pressure ratio (P50/P2)", "--"), ("Ps30", "Static pressure at HPC outlet", "psia"),
           ("phi", "Ratio of fuel flow to Ps30", "pps/psi"), ("NRf", "Corrected fan speed", "rpm"), ("NRc", "Corrected core speed", "rpm"),
           ("BPR", "Bypass Ratio", "--"), ("farB", "Burner fuel-air ratio", "--"), ("htBleed", "Bleed Enthalpy", "--"),
           ("Nf_dmd", "Demanded fan speed", "rpm"), ("PCNfR_dmd", "Demanded corrected fan speed", "rpm"),
           ("W31", "HPT coolant bleed", "lbm/s"), ("W32", "LPT coolant bleed", "lbm/s")]
    src = [dict(name="unit number", datatype="integer", description="unit number (engine in the fleet)", col="unit"),
           dict(name="time", datatype="integer", description="time, in cycles", col="time"),
           dict(name="operational setting 1", datatype="float", description="operational setting 1", col="os1")]
    for i, (sym, d, u) in enumerate(tab, 1):
        src.append(dict(name=sym, datatype="float", unit=u, description=d, col=f"s{i}"))
    tgt = [
        (T("Fan/Temperature.inlet", "Fan inlet (total temperature)", "TEMPERATURE"),
         G(["T2"], "degR", tags=["offset_conversion"], why="°R -> °C")),
        (T("HPC/Temperature.outlet", "High-pressure compressor outlet (total temperature)", "TEMPERATURE"),
         G(["T30"], "degR", tags=["offset_conversion"], why="°R -> °C")),
        (T("LPT/Temperature.outlet", "Low-pressure turbine outlet (total temperature)", "TEMPERATURE"),
         G(["T50"], "degR", tags=["offset_conversion"], why="°R -> °C")),
        (T("Fan/PressureAbsolute.inlet", "Fan inlet", "PRESSURE_ABSOLUTE"),
         G(["P2"], "psi", tags=["pressure_reference", "scale_conversion"], why="psia -> Pa (absolute)")),
        (T("HPC/PressureAbsolute.outlet.total", "High-pressure compressor outlet (total pressure)", "PRESSURE_ABSOLUTE"),
         G(["P30"], "psi", tags=["pressure_reference", "scale_conversion", "static_vs_total"], why="total (not static Ps30) pressure, psia")),
        (T("BypassDuct/Pressure", "Bypass duct", "PRESSURE"),
         G([], tags=["pressure_reference", "valid_non_match"], why="all pressures documented as psia (absolute); no gauge pressure")),
        (T("Fan/RotaryVelocity.actual", "Fan", "ROTARY_VELOCITY", subtype="ACTUAL"),
         G(["Nf"], "revolution/minute", tags=["setpoint", "identity"], why="physical fan speed (not corrected, not demanded)")),
        (T("Fan/RotaryVelocity.commanded", "Fan", "ROTARY_VELOCITY", subtype="COMMANDED"),
         G(["Nf_dmd"], "revolution/minute", tags=["setpoint", "identity"], why="demanded fan speed")),
        (T("Core/RotaryVelocity.actual", "Engine core", "ROTARY_VELOCITY", subtype="ACTUAL"),
         G(["Nc"], "revolution/minute", tags=["setpoint", "identity"], why="physical core speed")),
        (T("HPT/Flow.coolant", "HPT coolant bleed", "FLOW"),
         G([], tags=["dimension", "valid_non_match"], why="coolant bleed in lbm/s is a mass flow; FLOW is volumetric")),
        (T("Engine/DeviceUuid", "Engine", "DEVICE_UUID"),
         G([], tags=["identifier_semantics", "valid_non_match"], why="unit number is a fleet-local index, not a UUID")),
        (T("Engine/Timestamp", "Engine", "TIMESTAMP"),
         G([], tags=["temporal", "valid_non_match"], why="'time, in cycles' is a cycle index, not a timestamp")),
    ]
    schema_desc = "NASA C-MAPSS Turbofan Engine Degradation Simulation Data Set (FD001): multivariate time series, one row per operational cycle, 21 sensor outputs (Saxena et al., 2008, Table 2)."
    return "cmapss", schema_desc, df, src, tgt


FAMILIES = [fam_ai4i, fam_hydraulic, fam_ccpp, fam_gasturbine, fam_naval, fam_metropt, fam_steel, fam_cmapss]
SPLIT = {"ai4i": "dev", "hydraulic": "dev", "ccpp": "test", "gasturbine": "test", "naval": "test",
         "metropt3": "test", "steel": "test", "cmapss": "test"}


def to_value(v):
    if isinstance(v, (list, np.ndarray)):
        return [fmt(x) for x in list(v)]
    if isinstance(v, float) and np.isnan(v):
        return None
    return fmt(v)


def main():
    OUT_S.mkdir(parents=True, exist_ok=True); OUT_G.mkdir(parents=True, exist_ok=True)
    gold_all, index = {}, []
    for fn in FAMILIES:
        fam, desc, df, src, tgt = fn()
        n = len(df)
        sample_rows = list(range(min(3, n)))
        inst_rows = sorted(RNG.choice(np.arange(3, n), size=min(N_INST, n - 3), replace=False).tolist())
        attrs = []
        for s in src:
            col = s.pop("col")
            vals = [to_value(df.iloc[i][col]) for i in sample_rows]
            if s.get("structure", "").startswith("array"):
                vals = [v[:6] for v in vals[:2]]  # visible preview of the first values of two cycles
            attrs.append(dict(s, sample_values=vals, extra={"column": col}))
        source = {"schema_id": f"B_{fam}_source", "role": "source", "family": fam, "description": desc, "attributes": attrs}
        target = {"schema_id": f"B_{fam}_target", "role": "target", "family": fam,
                  "description": "MTConnect 2.7 device information model (researcher-constructed selection of standard DataItem types).",
                  "attributes": [t for t, _ in tgt]}
        instances = []
        for i in inst_rows:
            rec = {}
            for a in attrs:
                rec[a["name"]] = to_value(df.iloc[i][a["extra"]["column"]])
            instances.append(rec)
        pair = {"pair_id": f"B_{fam}", "dataset": "B", "family": fam, "split": SPLIT[fam],
                "source": source, "target": target}
        (OUT_S / f"B_{fam}.json").write_text(json.dumps(pair, indent=1, ensure_ascii=False))
        (OUT_S / f"B_{fam}_instances.json").write_text(json.dumps(instances, ensure_ascii=False))
        gold_all[f"B_{fam}"] = {t["name"]: dict(g, target_unit=t.get("unit")) for t, g in tgt}
        index.append({"pair_id": f"B_{fam}", "family": fam, "split": SPLIT[fam], "n_source": len(attrs),
                      "n_target": len(tgt), "n_instances": len(instances)})
    (OUT_G / "dataset_b_gold.json").write_text(json.dumps(gold_all, indent=1, ensure_ascii=False))
    pd.DataFrame(index).to_csv(OUT_S / "index.csv", index=False)
    print(pd.DataFrame(index).to_string())


if __name__ == "__main__":
    main()
