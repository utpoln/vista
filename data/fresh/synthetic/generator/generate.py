#!/usr/bin/env python
"""Latent-world generator for the fresh synthetic schema-mapping benchmark (dataset "S").

Deterministic: SEED below, numpy default_rng([SEED, pair_index]).
Run:  .venv/bin/python -I data/fresh/synthetic/generator/generate.py

Model
-----
For each of 12 assets we declare LATENT signals (true quantity kind, SI value, pressure
reference, role actual/commanded, optional per-row trace = time window or spatial array).
Rows are simulated in SI.  A vendor source export is RENDERED from the latent signals
(vendor unit spelling, vendor unit, vendor pressure reference, windowed statistic or array),
and a selection of MTConnect 2.7 DataItems is declared with a binding to the latent signal
(or none).  Reference answers (source column, reduce, ops) are derived only from those
bindings; ops are computed from the conversion factors in table U (authoritative sources cited).
Latent target values are computed from the un-rounded latent signal, not from the export.

Only public conventions are used: SI Brochure (9th ed.), NIST SP 811 (2008) App. B,
ISO 80000, UCUM, and the MTConnect 2.7 XSD/sample-type table.
"""
import datetime as _dt
import json
import math
import os
import re

import numpy as np

SEED = 20261215
N_SAMPLE = 4          # rows 0..3 -> sample_values (arrays: rows 0..2)
N_INST = 25           # rows 4..28 -> held-out instances
N_ROWS = N_SAMPLE + N_INST

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.dirname(HERE)                         # data/fresh/synthetic
PROJ = os.path.abspath(os.path.join(OUT, "..", "..", ".."))
XSD = os.path.join(PROJ, "data", "raw", "mtconnect", "MTConnectDevices_2.7.xsd")
CSV = os.path.join(PROJ, "data", "processed", "mtconnect_sample_types.csv")

# Latent-world constant: every site's barometric pressure is the standard atmosphere.
P_ATM = 101325.0        # Pa, standard atmosphere (SI Brochure; NIST SP 811 B.8 "atmosphere, standard")
G0 = 9.80665            # m/s^2, standard acceleration of gravity (CGPM 1901; NIST SP 811 B.8)
LB = 0.45359237         # kg, international avoirdupois pound (exact; NIST SP 811 B.8)
INCH = 0.0254           # m, exact
FOOT = 0.3048           # m, exact
USGAL = 3.785411784e-3  # m^3, US liquid gallon (exact; NIST SP 811 B.8)

# ---------------------------------------------------------------------------------------
# Unit table: key -> (dimension tag, a, b) with  SI = a * x + b
# ---------------------------------------------------------------------------------------
U = {
    # thermodynamic temperature, SI base kelvin (NIST SP 811 4.2.1.1, B.8)
    "degC": ("temp", 1.0, 273.15),
    "degF": ("temp", 5.0 / 9.0, 273.15 - 32.0 * 5.0 / 9.0),
    "K": ("temp", 1.0, 0.0),
    # pressure, Pa (NIST SP 811 B.8)
    "Pa": ("pres", 1.0, 0.0), "kPa": ("pres", 1e3, 0.0), "MPa": ("pres", 1e6, 0.0),
    "bar": ("pres", 1e5, 0.0), "mbar": ("pres", 1e2, 0.0),
    "psi": ("pres", LB * G0 / INCH ** 2, 0.0),           # 6894.757293168... Pa (lbf/in^2)
    "inH2O": ("pres", 249.08891, 0.0),                    # inch of water, conventional (NIST SP 811 B.8: 2.490 889 E+02)
    "mmH2O": ("pres", G0, 0.0),                           # mm of water, conventional = 9.80665 Pa
    "Torr": ("pres", P_ATM / 760.0, 0.0),                 # torr = 101325/760 Pa (NIST SP 811 B.8)
    # rotational speed, SI-coherent base rev/s (1 r/min = 1/60 r/s); rad/s via 2*pi rad per revolution (ISO 80000-3)
    "rps": ("rot", 1.0, 0.0), "rpm": ("rot", 1.0 / 60.0, 0.0),
    # frequency, Hz; strokes per minute = 1/60 Hz
    "Hz": ("freq", 1.0, 0.0), "per_min": ("freq", 1.0 / 60.0, 0.0),
    # dimensionless ratio (ISO 80000-1: % = 0.01, ppm = 1e-6)
    "fraction": ("ratio", 1.0, 0.0), "percent": ("ratio", 0.01, 0.0), "ppm": ("ratio", 1e-6, 0.0),
    # energy, J (kWh = 3.6e6 J exactly)
    "J": ("energy", 1.0, 0.0), "kWh": ("energy", 3.6e6, 0.0),
    # active power, W; mechanical horsepower = 550 ft*lbf/s = 745.69987158227022 W (NIST SP 811 B.8)
    "W": ("power", 1.0, 0.0), "kW": ("power", 1e3, 0.0), "hp": ("power", 550 * FOOT * LB * G0, 0.0),
    "VA": ("apparent", 1.0, 0.0), "kVA": ("apparent", 1e3, 0.0),
    "kvar": ("reactive", 1e3, 0.0),
    # volumetric flow, m^3/s
    "L/s": ("vflow", 1e-3, 0.0), "m3/h": ("vflow", 1.0 / 3600.0, 0.0), "gpm": ("vflow", USGAL / 60.0, 0.0),
    "L/min": ("vflow", 1e-3 / 60.0, 0.0), "L/h": ("vflow", 1e-3 / 3600.0, 0.0),
    # quantities with no MTConnect counterpart in this selection (kept distinct on purpose)
    "Nm3/h": ("std_vflow", 1.0 / 3600.0, 0.0),            # volume at normal conditions, not actual volume
    "t/h": ("mflow", 1000.0 / 3600.0, 0.0), "kg/h": ("mflow", 1.0 / 3600.0, 0.0),
    "mg/m3": ("massconc", 1e-6, 0.0), "mg/Nm3": ("massconc_std", 1e-6, 0.0),
    "mbarL/s": ("throughput", 0.1, 0.0),                  # mbar*L/s = 100 Pa * 1e-3 m^3 / s = 0.1 Pa m^3/s
    # mass, kg
    "kg": ("mass", 1.0, 0.0), "g": ("mass", 1e-3, 0.0), "t": ("mass", 1e3, 0.0), "lb": ("mass", LB, 0.0),
    # force, N (kgf = 9.80665 N; short ton-force = 2000 lbf; NIST SP 811 B.8)
    "N": ("force", 1.0, 0.0), "kN": ("force", 1e3, 0.0), "tonf_us": ("force", 2000 * LB * G0, 0.0),
    # torque, N*m; vendor percent-of-nominal torque where 100 % = 4200 N*m (documented in S_05 export)
    "N.m": ("torque", 1.0, 0.0), "pctTq4200": ("torque", 42.0, 0.0),
    # length, m
    "m": ("len", 1.0, 0.0), "mm": ("len", 1e-3, 0.0), "in": ("len", INCH, 0.0),
    # velocity, m/s
    "mm/s": ("vel", 1e-3, 0.0), "mm/min": ("vel", 1e-3 / 60.0, 0.0), "ft/min": ("vel", FOOT / 60.0, 0.0),
    # time, s
    "s": ("time", 1.0, 0.0), "ms": ("time", 1e-3, 0.0), "min": ("time", 60.0, 0.0), "h": ("time", 3600.0, 0.0),
    # electrical
    "A": ("cur", 1.0, 0.0), "V": ("volt", 1.0, 0.0), "Vdc": ("volt_dc", 1.0, 0.0),
    # acceleration (standard gravity g_n = 9.80665 m/s^2)
    "mm/s2": ("acc", 1e-3, 0.0), "g0": ("acc", G0, 0.0),
    # conductivity: 1 uS/cm = 1e-6 S / 1e-2 m = 1e-4 S/m
    "S/m": ("cond", 1.0, 0.0), "uS/cm": ("cond", 1e-4, 0.0),
    "pH": ("ph", 1.0, 0.0),
}
READ = {  # plain readable names for reference.json "src_unit"
    "degC": "degree Celsius", "degF": "degree Fahrenheit", "Pa": "pascal", "kPa": "kilopascal",
    "MPa": "megapascal", "bar": "bar", "mbar": "millibar", "psi": "pound-force per square inch",
    "inH2O": "inch of water (conventional)", "mmH2O": "millimetre of water (conventional)", "Torr": "torr",
    "rps": "revolution per second", "rpm": "revolution per minute", "Hz": "hertz", "per_min": "strokes per minute",
    "fraction": "dimensionless fraction (0-1)", "percent": "percent", "ppm": "parts per million (by volume)",
    "kWh": "kilowatt hour", "W": "watt", "kW": "kilowatt", "hp": "horsepower (mechanical)", "kVA": "kilovolt-ampere",
    "L/s": "litre per second", "m3/h": "cubic metre per hour", "gpm": "US gallon per minute",
    "L/min": "litre per minute", "L/h": "litre per hour", "kg": "kilogram", "g": "gram", "t": "tonne",
    "lb": "pound (mass)", "N": "newton", "kN": "kilonewton", "tonf_us": "short ton-force (2000 lbf)",
    "pctTq4200": "percent of nominal torque (100 % = 4200 N m)", "mm": "millimetre", "in": "inch",
    "mm/s": "millimetre per second", "mm/min": "millimetre per minute", "ft/min": "foot per minute",
    "s": "second", "ms": "millisecond", "min": "minute", "h": "hour", "A": "ampere", "V": "volt",
    "Vdc": "volt (DC)", "mm/s2": "millimetre per second squared", "g0": "standard gravity (g_n)",
    "S/m": "siemens per metre", "uS/cm": "microsiemens per centimetre", "pH": "pH",
}
MTC_UNIT = {
    "CELSIUS": "degC", "PASCAL": "Pa", "REVOLUTION/MINUTE": "rpm", "PERCENT": "percent",
    "WATT_SECOND": "J", "WATT": "W", "VOLT_AMPERE": "VA", "LITER/SECOND": "L/s", "KILOGRAM": "kg",
    "NEWTON": "N", "NEWTON_METER": "N.m", "MILLIMETER": "mm", "MILLIMETER/SECOND": "mm/s",
    "SECOND": "s", "AMPERE": "A", "VOLT": "V", "HERTZ": "Hz", "MILLIMETER/SECOND^2": "mm/s2",
    "SIEMENS/METER": "S/m", "PH": "pH",
}
# Default MTConnect units per SAMPLE type (from the sample-type table); VOLTAGE_DC uses VOLT for DC
TYPE_UNIT_OVERRIDE = {"VOLTAGE_DC": "Vdc"}

STAT_VIEW = {"AVERAGE": "mean", "MAXIMUM": "max", "MINIMUM": "min"}


# ---------------------------------------------------------------------------------------
# helpers to declare a pair
# ---------------------------------------------------------------------------------------
def S(qk, gen, *args, n=None, tsd=0.0, shape=None, profile=None, ref=None, role=None, note="", **kw):
    """latent signal. gen: normal(mean,sd) | choice(values) | counter(start,inc,incsd). SI units."""
    return dict(qk=qk, gen=gen, args=args, n=n, tsd=tsd, shape=shape, profile=profile, ref=ref,
                role=role, note=note, **kw)


def A(kind, scope="", note="", **kw):
    """latent non-numeric (identifier / time / label) variable"""
    return dict(kind=kind, scope=scope, note=note, **kw)


def N(name, desc, unit, sig, u, dec=2, view="inst", ref=None, dt="float", sigfig=None):
    return dict(name=name, desc=desc, unit=unit, sig=sig, u=u, dec=dec, view=view, ref=ref, dt=dt, sigfig=sigfig)


def ARR(name, desc, unit, sig, u, dec=1, ref=None):
    return dict(name=name, desc=desc, unit=unit, sig=sig, u=u, dec=dec, view="array", ref=ref, dt="float", sigfig=None)


def X(name, dt, desc, aux, fmt=None, unit=None):
    return dict(name=name, desc=desc, unit=unit, aux=aux, fmt=fmt, dt=dt)


def T(name, typ, unit=None, cat="SAMPLE", sub=None, stat=None, dt="float", ref=None, sig=None, src=None,
      aux=None, tfmt=None, ops=None, view=None, tags=(), rat="", ctx=""):
    return dict(name=name, type=typ, unit=unit, cat=cat, sub=sub, stat=stat, dt=dt, ref=ref, sig=sig, src=src,
                aux=aux, tfmt=tfmt, ops=ops, view=view, tags=list(tags), rat=rat, ctx=ctx)


SYN = ("SYNTHETIC: generated by a latent-world simulator for benchmarking; this is not real plant data. ")

# ---------------------------------------------------------------------------------------
# pair definitions
# ---------------------------------------------------------------------------------------
PAIRS = []


def pair(fn):
    PAIRS.append(fn)
    return fn


@pair
def s01():
    sig = {
        "p_dis": S("pressure", "normal", P_ATM + 8.2e5, 0.15e5, ref="absolute-latent", role="actual"),
        "p_sp": S("pressure", "choice", [P_ATM + 8.0e5, P_ATM + 8.5e5], role="commanded"),
        "p_in": S("pressure", "normal", 97500.0, 400.0, role="actual"),
        "dp_of": S("differential pressure", "normal", 0.55e5, 0.05e5, ref="differential"),
        "t_dis": S("temperature", "normal", 273.15 + 84, 3.0),
        "t_oil": S("temperature", "normal", 273.15 + 71, 2.0),
        "t_amb": S("temperature", "normal", 273.15 + 24, 2.0),
        "n_mot": S("rotational speed", "normal", 49.4, 0.3),
        "i_mot": S("electric current (AC rms)", "normal", 182.0, 12.0, n=60, tsd=6.0, note="1 Hz samples in 60 s window"),
        "p_el": S("active power", "normal", 108e3, 6e3),
        "e_tot": S("electrical energy (cumulative meter)", "counter", 123456.0 * 3.6e6, 6.48e6, 3e5),
        "h_run": S("operating time (cumulative)", "counter", 41250 * 3600.0, 60.0, 0.0),
        "load": S("loaded-time ratio", "normal", 0.82, 0.08, lo=0.0, hi=1.0),
    }
    aux = {
        "ts": A("time", "event time", start="2026-02-02T00:00:00", dt=60),
        "ts_ing": A("lag", "logging/processing time", ref="ts", lo=3, hi=45),
        "rec": A("seq", "row index", start=1, step=1),
        "sn": A("const", "device serial", value="AC-7A-004417"),
    }
    cols = [
        X("Timestamp_UTC", "timestamp", "Controller sample time at end of the 1-minute logging window (UTC, ISO 8601).", "ts", "iso_z"),
        X("ingest_time", "timestamp", "Time the record was written to the historian (UTC).", "ts_ing", "iso_z"),
        X("rec_no", "integer", "Running record number in this export file.", "rec"),
        X("Unit_SN", "string", "Compressor package serial number.", "sn"),
        N("P_disch", "Discharge pressure at package outlet.", "barg", "p_dis", "bar", 3, ref="gauge"),
        N("P_inlet", "Air-end inlet pressure downstream of the intake filter, absolute.", "mbar(a)", "p_in", "mbar", 1, ref="absolute"),
        N("dP_OilFilt", "Oil filter differential pressure.", "bar", "dp_of", "bar", 3),
        N("P_set", "Unload pressure set point.", "bar g", "p_sp", "bar", 2, ref="gauge"),
        N("T_disch", "Discharge air temperature.", "°F", "t_dis", "degF", 2),
        N("T_oil", "Oil injection temperature.", "°C", "t_oil", "degC", 2),
        N("T_amb", "Ambient temperature in compressor room.", "deg C", "t_amb", "degC", 2),
        N("MotorSpeed", "Main motor shaft speed.", "1/s", "n_mot", "rps", 3),
        N("I_mot_avg", "Main motor current, mean of 1-s samples over the logging window.", "A", "i_mot", "A", 2, view="mean"),
        N("I_mot_max", "Main motor current, highest 1-s sample in the logging window.", "A", "i_mot", "A", 2, view="max"),
        N("P_el", "Electrical input power.", "kW", "p_el", "kW", 2),
        N("E_tot", "Energy meter reading (cumulative since installation).", "kW·h", "e_tot", "kWh", 2),
        N("RunHrs", "Running hours counter.", "h", "h_run", "h", 3),
        N("LoadRatio", "Share of the window spent loaded (0..1).", "-", "load", "fraction", 4),
    ]
    tg = [
        T("Compressor/PRESSURE.discharge", "PRESSURE", "PASCAL", sub="ACTUAL", ref="gauge", sig="p_dis", src="P_disch",
          tags=["scale_conversion", "pressure_reference", "unit_spelling"], rat="P_disch is the gauge discharge pressure in bar; Pa = bar*1e5.", ctx="Measured at the package discharge."),
        T("Compressor/PRESSURE_ABSOLUTE.inlet", "PRESSURE_ABSOLUTE", "PASCAL", ref="absolute", sig="p_in", src="P_inlet",
          tags=["scale_conversion", "pressure_reference", "unit_spelling"], rat="P_inlet is absolute inlet pressure in mbar; Pa = mbar*100.", ctx="Air-end inlet."),
        T("Compressor/PRESSURE.discharge_setpoint", "PRESSURE", "PASCAL", sub="COMMANDED", ref="gauge", sig="p_sp", src="P_set",
          tags=["setpoint", "scale_conversion", "pressure_reference"], rat="P_set is the commanded (unload) discharge pressure, gauge bar.", ctx="Commanded discharge pressure."),
        T("Compressor/TEMPERATURE.discharge", "TEMPERATURE", "CELSIUS", sig="t_dis", src="T_disch",
          tags=["offset_conversion", "unit_spelling", "sibling_same_dimension"], rat="Discharge air temperature exported in degF.", ctx="Discharge air."),
        T("Compressor/TEMPERATURE.oil", "TEMPERATURE", "CELSIUS", sig="t_oil", src="T_oil",
          tags=["identity", "sibling_same_dimension"], rat="Oil injection temperature, already degC; ambient is a same-unit sibling.", ctx="Injection oil."),
        T("Motor/ROTARY_VELOCITY", "ROTARY_VELOCITY", "REVOLUTION/MINUTE", sub="ACTUAL", sig="n_mot", src="MotorSpeed",
          tags=["quantity_kind_ambiguity", "scale_conversion", "unit_spelling"], rat="MotorSpeed in 1/s means revolutions per second (not rad/s, not Hz); rpm = 60*x.", ctx="Main drive motor."),
        T("Motor/AMPERAGE_AC.average", "AMPERAGE_AC", "AMPERE", stat="AVERAGE", sig="i_mot", src="I_mot_avg",
          tags=["aggregation", "identity", "sibling_same_dimension"], rat="Window mean current; I_mot_max is the window maximum sibling.", ctx="Main drive motor."),
        T("Motor/ELECTRICAL_ENERGY", "ELECTRICAL_ENERGY", "WATT_SECOND", sig="e_tot", src="E_tot",
          tags=["quantity_kind_ambiguity", "scale_conversion", "unit_spelling"], rat="Cumulative energy in kWh; 1 kWh = 3.6e6 W*s; P_el (kW) is power, not energy.", ctx="Main drive motor energy meter."),
        T("Compressor/EQUIPMENT_TIMER.operating", "EQUIPMENT_TIMER", "SECOND", sub="OPERATING", sig="h_run", src="RunHrs",
          tags=["temporal", "scale_conversion"], rat="Running hours counter in h; s = 3600*h.", ctx="Package operating hours."),
        T("Compressor/CLOCK_TIME", "CLOCK_TIME", None, cat="EVENT", dt="timestamp", aux="ts", tfmt="iso_z", src="Timestamp_UTC",
          ops=[{"op": "identity"}], tags=["temporal", "identity"], rat="Timestamp_UTC is the controller event time; ingest_time is historian write time.", ctx="Controller clock."),
        T("Compressor/HUMIDITY_RELATIVE", "HUMIDITY_RELATIVE", "PERCENT", tags=["valid_non_match"],
          rat="No humidity sensor exists on this package.", ctx="Intake air."),
        T("Motor/TEMPERATURE.winding", "TEMPERATURE", "CELSIUS", tags=["near_miss_non_match", "sibling_same_dimension"],
          rat="Winding temperature is not exported; oil, discharge and ambient temperatures are other locations.", ctx="Motor stator winding."),
    ]
    return dict(family="rotary screw air compressor", sig=sig, aux=aux, cols=cols, tg=tg,
                desc=SYN + "Vendor CSV export of a 110 kW oil-injected rotary screw compressor; one row per 1-minute logging window; values are snapshots at window end unless stated.")


@pair
def s02():
    prof = [80.0 * math.exp(-((k - 17) / 4.0) ** 2) - 20.0 for k in range(24)]
    sig = {
        "t_bz": S("temperature", "normal", 273.15 + 1452, 18.0),
        "t_be": S("temperature", "normal", 273.15 + 1065, 15.0),
        "t_shell": S("temperature (spatial profile)", "normal", 273.15 + 290, 12.0, n=24, tsd=8.0, profile=prof,
                     note="24 axial sections of kiln shell, inlet to outlet"),
        "n_kiln": S("rotational speed", "normal", 3.6 / 60.0, 0.08 / 60.0),
        "co": S("amount fraction CO", "normal", 450e-6, 120e-6, lo=50e-6),
        "o2": S("amount fraction O2", "normal", 0.032, 0.004),
        "nox": S("mass concentration NOx", "normal", 820e-6, 60e-6),
        "feed": S("mass flow rate", "normal", 245.0 * 1000 / 3600, 4.0 * 1000 / 3600),
        "coal": S("mass flow rate", "normal", 21.0 * 1000 / 3600, 0.8 * 1000 / 3600),
        "p_hood": S("pressure", "normal", P_ATM - 42.0, 6.0),
        "p_md": S("active power", "normal", 410e3, 25e3),
        "i_md": S("electric current", "normal", 690.0, 35.0),
        "fan": S("speed demand ratio", "normal", 0.86, 0.02),
    }
    aux = {
        "ts": A("time", "event time", start="2026-01-11T00:00:00", dt=600),
        "shift": A("choice", "label", values=["A", "B", "C"]),
        "qok": A("choice", "flag", values=[True, True, True, False]),
    }
    cols = [
        X("DateTime", "timestamp", "Snapshot time, plant local time with UTC offset.", "ts", "iso_off:330"),
        X("Shift", "string", "Shift letter.", "shift"),
        X("Quality_OK", "boolean", "Historian quality flag for the row.", "qok"),
        N("KLN1_BZT", "Burning zone temperature (two-colour pyrometer in kiln hood).", "°C", "t_bz", "degC", 1),
        N("KLN1_BET", "Back-end (kiln inlet) gas temperature.", "°C", "t_be", "degC", 1),
        ARR("KLN1_SHELL", "Shell scanner: temperature of each of 24 axial sections, kiln inlet to outlet.", "°C", "t_shell", "degC", 1),
        N("KLN1_SPD", "Kiln drive.", None, "n_kiln", "rpm", 3),
        N("KLN1_CO", "Kiln inlet CO (analyser, dry basis).", "ppm", "co", "ppm", 1),
        N("KLN1_O2", "Kiln inlet O2 (analyser, dry basis).", "Vol.-%", "o2", "percent", 3),
        N("KLN1_NOX", "Kiln inlet NOx.", "mg/Nm³", "nox", "mg/Nm3", 1),
        N("KLN1_FEED", "Kiln feed (raw meal) rate, solid flow meter.", "t/h", "feed", "t/h", 2),
        N("KLN1_COAL", "Main burner coal rate.", "t/h", "coal", "t/h", 3),
        N("HOOD_DRAFT", "Kiln hood draught, static pressure relative to ambient.", "mm WC", "p_hood", "mmH2O", 3, ref="gauge"),
        N("MD_PWR", "Kiln main drive motor power.", "kW", "p_md", "kW", 1),
        N("MD_CUR", "Kiln main drive motor current.", "A", "i_md", "A", 1),
        N("IDF_SPD", "ID fan speed demand.", "%", "fan", "percent", 2),
    ]
    tg = [
        T("Kiln/TEMPERATURE.burning_zone", "TEMPERATURE", "CELSIUS", sig="t_bz", src="KLN1_BZT",
          tags=["identity", "sibling_same_dimension"], rat="Burning zone pyrometer temperature, degC; back-end gas temperature is a same-unit sibling.", ctx="Burning (sintering) zone."),
        T("Kiln/TEMPERATURE.inlet_gas", "TEMPERATURE", "CELSIUS", sig="t_be", src="KLN1_BET",
          tags=["identity", "sibling_same_dimension"], rat="Back-end = kiln inlet gas temperature, degC.", ctx="Kiln inlet (back end) gas."),
        T("Kiln/TEMPERATURE.shell", "TEMPERATURE", "CELSIUS", stat="MAXIMUM", sig="t_shell", src="KLN1_SHELL",
          tags=["cardinality", "aggregation"], rat="Maximum over the 24-section shell scan array.", ctx="Kiln shell, hottest section."),
        T("Kiln/ROTARY_VELOCITY", "ROTARY_VELOCITY", "REVOLUTION/MINUTE", sub="ACTUAL", sig="n_kiln", src="KLN1_SPD",
          tags=["undocumented_semantics", "identity"], rat="KLN1_SPD is kiln rotation in r/min, but neither unit nor quantity is documented.", ctx="Kiln tube rotation."),
        T("Kiln/CONCENTRATION.co_inlet", "CONCENTRATION", "PERCENT", sig="co", src="KLN1_CO",
          tags=["quantity_kind_ambiguity", "scale_conversion"], rat="CO amount fraction in ppm; percent = ppm*1e-4.", ctx="CO at kiln inlet."),
        T("Kiln/CONCENTRATION.o2_inlet", "CONCENTRATION", "PERCENT", sig="o2", src="KLN1_O2",
          tags=["identity", "unit_spelling", "sibling_same_dimension"], rat="O2 in volume percent equals percent.", ctx="O2 at kiln inlet."),
        T("Kiln/FLOW.feed", "FLOW", "LITER/SECOND", tags=["near_miss_non_match", "quantity_kind_ambiguity"],
          rat="Only mass feed rates (t/h) exist; bulk density is unknown so no volumetric flow is available.", ctx="Raw meal feed."),
        T("Hood/PRESSURE", "PRESSURE", "PASCAL", ref="gauge", sig="p_hood", src="HOOD_DRAFT",
          tags=["pressure_reference", "scale_conversion", "unit_spelling"], rat="Hood draught gauge pressure in mm water column; Pa = 9.80665*x.", ctx="Kiln hood static pressure."),
        T("MainDrive/WATTAGE", "WATTAGE", "WATT", sig="p_md", src="MD_PWR",
          tags=["scale_conversion"], rat="Main drive power kW -> W.", ctx="Kiln main drive."),
        T("MainDrive/TORQUE", "TORQUE", "NEWTON_METER", tags=["near_miss_non_match"],
          rat="No torque signal is exported; motor speed/gear ratio needed to derive it are not available.", ctx="Kiln main drive."),
    ]
    return dict(family="rotary cement kiln", sig=sig, aux=aux, cols=cols, tg=tg,
                desc=SYN + "Process historian extract for a cement rotary kiln line; one row per 10-minute snapshot.")


@pair
def s03():
    sig = {
        "s_act": S("rotational speed", "normal", 200.0, 0.6, role="actual"),
        "s_cmd": S("rotational speed", "choice", [200.0, 11500 / 60.0], role="commanded"),
        "load": S("load ratio", "normal", 0.47, 0.06),
        "pwr": S("active power", "normal", 9.8e3, 0.8e3),
        "f_act": S("path feedrate", "normal", 0.04, 0.003, role="actual"),
        "f_ovr": S("feed override ratio", "choice", [1.0, 0.9, 1.1]),
        "t_spdl": S("temperature", "normal", 273.15 + 38, 2.0),
        "t_cool": S("temperature", "normal", 273.15 + 24, 1.5),
        "vib": S("acceleration RMS", "normal", 0.42 * G0, 0.06 * G0),
        "ct": S("cycle duration", "normal", 412.0, 4.0),
    }
    aux = {
        "ts": A("time", "event time (cycle start)", start="2026-04-20T05:00:00", dt=420, jitter=20),
        "up": A("lag", "logging/processing time", ref="ts", lo=430, hi=900, tz_min=120),
        "idx": A("seq", "row index", start=0, step=1),
        "serial": A("uniq", "global part serial", fmt="HSG-{:07d}", start=1048200, maxgap=3),
        "bpos": A("batchidx", "position within batch", size=40, offset=16),
        "prog": A("choice", "label", values=["O4711_HSG_OP10", "O4712_HSG_OP20"]),
        "tool": A("choice", "code", values=[3, 7, 12]),
    }
    cols = [
        X("cycle_start_ms", "integer", "Cycle start, Unix epoch milliseconds.", "ts", "epoch_ms"),
        X("uploaded", "timestamp", "Time record was uploaded to MES (local time).", "up", "naive_local:120"),
        X("idx", "integer", "Export row index.", "idx"),
        X("PartSerial", "string", "Laser-marked part serial number (unique across all production).", "serial"),
        X("BatchPos", "integer", "Position of the part in the current batch (1..40, restarts at each batch).", "bpos"),
        X("Prog", "string", "Active NC program.", "prog"),
        X("Tool", "integer", "Active tool pocket at cycle end.", "tool"),
        N("S_act", "Spindle speed, encoder feedback at mid-cycle.", "min⁻¹", "s_act", "rpm", 1),
        N("S_cmd", "Spindle speed programmed (S word).", "min⁻¹", "s_cmd", "rpm", 0),
        N("SpLoad", "Spindle load relative to continuous rating.", "%", "load", "percent", 2),
        N("SpPwr", "Spindle motor power.", "kW", "pwr", "kW", 3),
        N("F_act", "Path feedrate, actual.", "mm/min", "f_act", "mm/min", 1),
        N("F_ovr", "Feed override.", "%", "f_ovr", "percent", 0),
        N("T_spdl", "Spindle front bearing temperature.", "°C", "t_spdl", "degC", 2),
        N("T_cool", "Coolant tank temperature.", "°C", "t_cool", "degC", 2),
        N("Vib_rms", "Spindle housing vibration, RMS acceleration 10 Hz-10 kHz.", "g", "vib", "g0", 4),
        N("CycleTime_ms", "Cycle duration, cycle start to cycle end.", "ms", "ct", "ms", 0, dt="integer"),
    ]
    tg = [
        T("Spindle/ROTARY_VELOCITY.actual", "ROTARY_VELOCITY", "REVOLUTION/MINUTE", sub="ACTUAL", sig="s_act", src="S_act",
          tags=["identity", "sibling_same_dimension"], rat="Encoder spindle speed; S_cmd is the commanded sibling with the same unit.", ctx="Main spindle, measured."),
        T("Spindle/ROTARY_VELOCITY.commanded", "ROTARY_VELOCITY", "REVOLUTION/MINUTE", sub="COMMANDED", sig="s_cmd", src="S_cmd",
          tags=["setpoint", "identity", "sibling_same_dimension"], rat="Programmed S word is the commanded speed.", ctx="Main spindle, commanded."),
        T("Path/PATH_FEEDRATE", "PATH_FEEDRATE", "MILLIMETER/SECOND", sub="ACTUAL", sig="f_act", src="F_act",
          tags=["scale_conversion", "unit_spelling"], rat="Feedrate mm/min -> mm/s (/60).", ctx="Path 1."),
        T("Spindle/LOAD", "LOAD", "PERCENT", sig="load", src="SpLoad", tags=["identity"],
          rat="Spindle load already in percent of rating.", ctx="Main spindle."),
        T("Controller/PART_UNIQUE_ID", "PART_UNIQUE_ID", None, cat="EVENT", sub="SERIAL_NUMBER", dt="string", aux="serial", tfmt="str",
          src="PartSerial", ops=[{"op": "identity"}], tags=["identifier", "identity"], rat="PartSerial is globally unique per part.", ctx="Part being machined."),
        T("Controller/PART_INDEX", "PART_INDEX", None, cat="EVENT", dt="integer", aux="bpos", tfmt="int", src="BatchPos",
          ops=[{"op": "identity"}], tags=["identifier", "identity"], rat="BatchPos is the sequence of the part within its batch; idx is only an export row index.", ctx="Part sequence in group."),
        T("Spindle/TEMPERATURE", "TEMPERATURE", "CELSIUS", sig="t_spdl", src="T_spdl",
          tags=["identity", "sibling_same_dimension"], rat="Spindle bearing temperature; coolant temperature is a same-unit sibling.", ctx="Spindle front bearing."),
        T("Spindle/ACCELERATION", "ACCELERATION", "MILLIMETER/SECOND^2", stat="ROOT_MEAN_SQUARE", sig="vib", src="Vib_rms",
          tags=["quantity_kind_ambiguity", "scale_conversion", "unit_spelling"], rat="RMS vibration in multiples of g_n; mm/s^2 = 9806.65*x.", ctx="Spindle housing vibration."),
        T("Controller/PROCESS_TIMER.cycle", "PROCESS_TIMER", "SECOND", sig="ct", src="CycleTime_ms",
          tags=["temporal", "scale_conversion"], rat="Elapsed cycle duration in ms -> s.", ctx="Part cycle duration."),
        T("Spindle/TORQUE", "TORQUE", "NEWTON_METER", tags=["near_miss_non_match"],
          rat="Only spindle power and load % are exported; no torque signal.", ctx="Main spindle."),
        T("Coolant/CONCENTRATION", "CONCENTRATION", "PERCENT", tags=["valid_non_match"],
          rat="Coolant concentration (refractometer) is not measured.", ctx="Coolant emulsion."),
    ]
    return dict(family="CNC machining centre spindle", sig=sig, aux=aux, cols=cols, tg=tg,
                desc=SYN + "MES part-cycle export of a 5-axis machining centre; one row per completed part.")


@pair
def s04():
    sig = {
        "p_suc": S("pressure", "normal", P_ATM + 0.42e5, 0.03e5, n=15, tsd=0.01e5),
        "p_dis": S("pressure", "normal", P_ATM + 6.1e5, 0.15e5, n=15, tsd=0.05e5, note="vendor gauge; reference not documented"),
        "q": S("volumetric flow", "normal", 0.060, 0.004, n=15, tsd=0.001),
        "f_vfd": S("frequency", "normal", 54.0, 1.5, n=15, tsd=0.2),
        "i_m": S("electric current", "normal", 148.0, 8.0, n=15, tsd=3.0),
        "p_m": S("active power", "normal", 105 * 745.7, 6 * 745.7, n=15, tsd=1500.0),
        "t_de": S("temperature", "normal", 333.15, 2.0, n=15, tsd=0.3),
        "t_nde": S("temperature", "normal", 329.0, 2.0, n=15, tsd=0.3),
        "t_wdg": S("temperature", "normal", 361.0, 3.0, n=15, tsd=0.4),
        "vib": S("vibration velocity RMS", "normal", 0.11 * INCH, 0.01 * INCH, n=15, tsd=0.002 * INCH),
        "tot": S("volume (cumulative)", "counter", 4.1e7 * USGAL, 54.0, 3.0),
    }
    aux = {
        "ts": A("time", "event time (interval end)", start="2026-05-01T00:15:00", dt=900),
        "tag": A("const", "asset tag", value="P-201B"),
        "run": A("choice", "state", values=["RUNNING"]),
        "leak": A("choice", "flag", values=[False, False, False, False, True]),
    }
    cols = [
        X("TimeStamp", "timestamp", "Interval end, site local time.", "ts", "naive_local:-300"),
        X("PumpTag", "string", "Asset tag.", "tag"),
        X("RUN_STS", "string", "Run status.", "run"),
        X("SEAL_LEAK", "boolean", "Seal leak detector.", "leak"),
        N("SUCT_PRESS", "Suction pressure.", "psig", "p_suc", "psi", 3, view="mean", ref="gauge"),
        N("DISCH_PRESS", "Discharge pressure.", "PSI", "p_dis", "psi", 2, view="mean", ref="gauge"),
        N("FLOW", "Pump flow.", "GPM", "q", "gpm", 1, view="mean"),
        N("VFD_FREQ", "Drive output frequency.", "Hz", "f_vfd", "Hz", 2, view="mean"),
        N("MTR_AMPS", "Motor current.", "A", "i_m", "A", 1, view="mean"),
        N("MTR_HP", "Motor power.", "HP", "p_m", "hp", 2, view="mean"),
        N("BRG_DE_TEMP", "Pump bearing temperature, drive end.", "°F", "t_de", "degF", 2, view="mean"),
        N("BRG_NDE_TEMP", "Pump bearing temperature, non-drive end.", "°F", "t_nde", "degF", 2, view="mean"),
        N("MTR_WDG_TEMP", "Motor winding temperature (RTD, hottest phase).", "°F", "t_wdg", "degF", 2, view="mean"),
        N("VIB_DE", "Pump DE bearing vibration velocity, RMS.", "in/s", "vib", "in_s", 5, view="mean"),
        N("TOTALIZER", "Flow totalizer (never reset); value at interval end.", "gal", "tot", "usgal", 0, dt="integer"),
    ]
    tg = [
        T("Pump/PRESSURE.suction", "PRESSURE", "PASCAL", stat="AVERAGE", ref="gauge", sig="p_suc", src="SUCT_PRESS",
          tags=["scale_conversion", "pressure_reference", "aggregation", "unit_spelling"], rat="15-min mean suction gauge pressure in psi (averaging documented at export level).", ctx="Pump suction."),
        T("Pump/PRESSURE.discharge", "PRESSURE", "PASCAL", stat="AVERAGE", ref="gauge", sig="p_dis", src="DISCH_PRESS",
          tags=["scale_conversion", "pressure_reference", "aggregation", "undocumented_semantics"], rat="Discharge transmitter is gauge in latent truth; the export does not state the reference.", ctx="Pump discharge."),
        T("Pump/FLOW", "FLOW", "LITER/SECOND", stat="AVERAGE", sig="q", src="FLOW",
          tags=["scale_conversion", "aggregation", "unit_spelling"], rat="US gpm -> L/s (3.785411784/60).", ctx="Pump discharge flow."),
        T("Pump/TEMPERATURE.bearing_de", "TEMPERATURE", "CELSIUS", stat="AVERAGE", sig="t_de", src="BRG_DE_TEMP",
          tags=["offset_conversion", "sibling_same_dimension", "aggregation"], rat="DE bearing in degF; NDE and winding are siblings.", ctx="Pump bearing, drive end."),
        T("Pump/TEMPERATURE.bearing_nde", "TEMPERATURE", "CELSIUS", stat="AVERAGE", sig="t_nde", src="BRG_NDE_TEMP",
          tags=["offset_conversion", "sibling_same_dimension", "aggregation"], rat="NDE bearing in degF.", ctx="Pump bearing, non-drive end."),
        T("Motor/TEMPERATURE.winding", "TEMPERATURE", "CELSIUS", stat="AVERAGE", sig="t_wdg", src="MTR_WDG_TEMP",
          tags=["offset_conversion", "sibling_same_dimension", "aggregation"], rat="Motor winding RTD in degF.", ctx="Motor stator winding."),
        T("Motor/AMPERAGE_AC", "AMPERAGE_AC", "AMPERE", stat="AVERAGE", sig="i_m", src="MTR_AMPS",
          tags=["identity", "aggregation"], rat="15-min mean motor current in A.", ctx="Pump motor."),
        T("Motor/WATTAGE", "WATTAGE", "WATT", stat="AVERAGE", sig="p_m", src="MTR_HP",
          tags=["scale_conversion", "unit_spelling", "aggregation"], rat="Electrical power reported in mechanical horsepower units; W = 745.6999*hp.", ctx="Pump motor."),
        T("Pump/ROTARY_VELOCITY", "ROTARY_VELOCITY", "REVOLUTION/MINUTE", tags=["near_miss_non_match", "quantity_kind_ambiguity"],
          rat="Only VFD output frequency is exported; shaft speed (slip, pole count) is not.", ctx="Pump shaft."),
        T("Motor/AMPERAGE_AC.max", "AMPERAGE_AC", "AMPERE", stat="MAXIMUM", tags=["near_miss_non_match", "aggregation"],
          rat="Only 15-min mean current is exported; the window maximum is not.", ctx="Pump motor."),
    ]
    return dict(family="centrifugal water pump", sig=sig, aux=aux, cols=cols, tg=tg,
                desc=SYN + "SCADA report export for a booster pump station. All analog points are 15-minute averages of 1-minute scans unless noted otherwise.")


@pair
def s05():
    sig = {
        "z1": S("temperature", "normal", 273.15 + 180, 1.2, role="actual"),
        "z2": S("temperature", "normal", 273.15 + 195, 1.2, role="actual"),
        "z3": S("temperature", "normal", 273.15 + 205, 1.5, role="actual", note="zone 3 is fan-cooled only, no heater set point"),
        "z4": S("temperature", "normal", 273.15 + 210, 1.2, role="actual"),
        "z1sp": S("temperature", "choice", [273.15 + 180.0], role="commanded"),
        "z2sp": S("temperature", "choice", [273.15 + 195.0, 273.15 + 197.0], role="commanded"),
        "z4sp": S("temperature", "choice", [273.15 + 210.0], role="commanded"),
        "p_melt": S("pressure", "normal", P_ATM + 2.4e7, 0.6e6),
        "t_melt": S("temperature", "normal", 273.15 + 213, 1.0),
        "n": S("rotational speed", "normal", 62 / 60.0, 0.5 / 60.0, role="actual"),
        "nsp": S("rotational speed", "choice", [62 / 60.0, 60 / 60.0], role="commanded"),
        "tq": S("torque", "normal", 2900.0, 120.0),
        "ld": S("current ratio", "normal", 0.66, 0.03),
        "out": S("mass flow rate", "normal", 310 / 3600.0, 6 / 3600.0),
        "v_pull": S("linear speed", "normal", 4.0 / 60.0, 0.05 / 60.0),
        "hop": S("mass", "normal", 85.0, 10.0),
        "vac": S("pressure", "normal", P_ATM - 0.35e5, 0.01e5),
    }
    aux = {
        "ts": A("time", "event time", start="2026-06-03T08:00:00", dt=5),
        "wo": A("const", "order", value="WO-26-1183"),
    }
    C = "℃"
    cols = [
        X("ts", "timestamp", "Controller timestamp (UTC).", "ts", "iso_z"),
        X("OrderNo", "string", "Production order.", "wo"),
        N("Z1_PV", "Barrel zone 1 temperature, actual.", C, "z1", "degC", 1),
        N("Z2_PV", "Barrel zone 2 temperature, actual.", C, "z2", "degC", 1),
        N("Z3_PV", "Barrel zone 3 temperature, actual (zone 3 is fan-cooled only; no heater set point).", C, "z3", "degC", 1),
        N("Z4_PV", "Barrel zone 4 temperature, actual.", C, "z4", "degC", 1),
        N("Z1_SP", "Barrel zone 1 temperature set point.", C, "z1sp", "degC", 0),
        N("Z2_SP", "Barrel zone 2 temperature set point.", C, "z2sp", "degC", 0),
        N("Z4_SP", "Barrel zone 4 temperature set point.", C, "z4sp", "degC", 0),
        N("MeltP", "Melt pressure before die.", "psi rel.", "p_melt", "psi", 1, ref="gauge"),
        N("MeltT", "Melt temperature, immersion probe in adapter.", C, "t_melt", "degC", 1),
        N("ScrewN", "Screw speed, actual.", "rpm", "n", "rpm", 2),
        N("ScrewN_SP", "Screw speed, set.", "rpm", "nsp", "rpm", 1),
        N("DrvTq", "Drive torque in % of nominal (100 % = 4200 N·m at the screw).", "% Mn", "tq", "pctTq4200", 2),
        N("DrvLoad", "Drive motor current in % of rated current.", "%", "ld", "percent", 2),
        N("Output", "Mass throughput (gravimetric dosing).", "kg/h", "out", "kg/h", 2),
        N("HaulOff", "Puller (haul-off) line speed.", "ft/min", "v_pull", "ft/min", 3),
        N("HopperWt", "Gravimetric hopper contents.", "lb", "hop", "lb", 2),
        N("Vac_tank", "Vacuum sizing tank pressure.", "mbar", "vac", "mbar", 1, ref="gauge"),
    ]
    tg = [
        T("Barrel/TEMPERATURE.zone2", "TEMPERATURE", "CELSIUS", sub="ACTUAL", sig="z2", src="Z2_PV",
          tags=["identity", "sibling_same_dimension"], rat="Zone 2 actual; zones 1/3/4 and set points share the unit.", ctx="Barrel heating zone 2, measured."),
        T("Barrel/TEMPERATURE.zone2_setpoint", "TEMPERATURE", "CELSIUS", sub="COMMANDED", sig="z2sp", src="Z2_SP",
          tags=["setpoint", "identity", "sibling_same_dimension"], rat="Zone 2 set point.", ctx="Barrel heating zone 2, commanded."),
        T("Barrel/TEMPERATURE.zone3_setpoint", "TEMPERATURE", "CELSIUS", sub="COMMANDED", tags=["near_miss_non_match", "setpoint"],
          rat="Zone 3 is fan-cooled only and has no heater set point; Z3_PV is the actual value.", ctx="Barrel zone 3, commanded."),
        T("Die/PRESSURE.melt", "PRESSURE", "PASCAL", ref="gauge", sig="p_melt", src="MeltP",
          tags=["scale_conversion", "pressure_reference", "unit_spelling"], rat="Melt pressure gauge ('rel.') in psi.", ctx="Melt before die."),
        T("Die/TEMPERATURE.melt", "TEMPERATURE", "CELSIUS", sig="t_melt", src="MeltT",
          tags=["identity", "sibling_same_dimension"], rat="Melt probe temperature.", ctx="Melt before die."),
        T("Screw/ROTARY_VELOCITY", "ROTARY_VELOCITY", "REVOLUTION/MINUTE", sub="ACTUAL", sig="n", src="ScrewN",
          tags=["identity", "sibling_same_dimension"], rat="Actual screw speed rpm.", ctx="Extruder screw, measured."),
        T("Screw/ROTARY_VELOCITY.setpoint", "ROTARY_VELOCITY", "REVOLUTION/MINUTE", sub="COMMANDED", sig="nsp", src="ScrewN_SP",
          tags=["setpoint", "identity", "sibling_same_dimension"], rat="Screw speed set value.", ctx="Extruder screw, commanded."),
        T("Screw/TORQUE", "TORQUE", "NEWTON_METER", sig="tq", src="DrvTq",
          tags=["scale_conversion", "quantity_kind_ambiguity"], rat="Percent of documented nominal 4200 N*m; N*m = 42*x.", ctx="Screw shaft."),
        T("Puller/VELOCITY", "VELOCITY", "MILLIMETER/SECOND", sig="v_pull", src="HaulOff",
          tags=["scale_conversion", "unit_spelling"], rat="ft/min -> mm/s (304.8/60).", ctx="Haul-off line speed."),
        T("Extruder/FLOW", "FLOW", "LITER/SECOND", tags=["near_miss_non_match", "quantity_kind_ambiguity"],
          rat="Only gravimetric mass throughput (kg/h) exists; melt density not given.", ctx="Extrudate output."),
        T("Hopper/MASS", "MASS", "KILOGRAM", sig="hop", src="HopperWt",
          tags=["scale_conversion", "quantity_kind_ambiguity", "unit_spelling"], rat="Hopper 'weight' is a mass in avoirdupois pounds; kg = 0.45359237*lb.", ctx="Feed hopper contents."),
    ]
    return dict(family="single-screw plastic pipe extruder", sig=sig, aux=aux, cols=cols, tg=tg,
                desc=SYN + "PLC data-logger export from a pipe extrusion line; one row per 5-second snapshot.")


@pair
def s06():
    sig = {
        "p_st": S("pressure", "normal", P_ATM + 1.05e6, 0.02e6, role="actual"),
        "p_sp": S("pressure", "choice", [P_ATM + 1.05e6, P_ATM + 1.10e6], role="commanded"),
        "p_fur": S("pressure", "normal", P_ATM + 0.35 * 249.08891, 0.05 * 249.08891),
        "t_fw": S("temperature", "normal", 273.15 + 105, 1.5),
        "t_flue": S("temperature", "normal", 273.15 + 185, 4.0),
        "o2": S("amount fraction O2", "normal", 0.031, 0.004),
        "q_fw": S("volumetric flow", "normal", 9.5 / 3600, 0.4 / 3600),
        "q_gas": S("normal volumetric flow", "normal", 720 / 3600, 30 / 3600),
        "m_st": S("mass flow rate", "normal", 9200 / 3600, 300 / 3600),
        "cond": S("electrolytic conductivity", "normal", 25e-4, 3e-4),
        "ph": S("pH", "normal", 9.3, 0.1),
        "zv": S("valve opening ratio", "normal", 0.58, 0.05),
        "fr": S("firing rate ratio", "normal", 0.62, 0.05),
        "lvl": S("level deviation from NWL", "normal", 0.004, 0.012),
    }
    aux = {
        "ts": A("time", "event time", start="2026-01-28T00:00:00", dt=60),
        "bd": A("choice", "flag", values=[False, False, False, True]),
        "bs": A("choice", "state", values=["HIGH_FIRE", "MODULATING", "MODULATING"]),
    }
    cols = [
        X("Zeit", "timestamp", "Zeitstempel / timestamp, local time ISO 8601 with offset.", "ts", "iso_off:60"),
        X("BD_VLV", "boolean", "Bottom blowdown valve open.", "bd"),
        X("Burner_State", "string", "Burner sequencer state.", "bs"),
        N("PI_101", "Steam header pressure.", "MPa(g)", "p_st", "MPa", 4, ref="gauge"),
        N("PIC_101_SP", "Steam pressure controller set point.", "MPa(g)", "p_sp", "MPa", 3, ref="gauge"),
        N("PI_102", "Furnace pressure (draft gauge).", "in. H₂O", "p_fur", "inH2O", 4, ref="gauge"),
        N("TI_201", "Feedwater temperature at economiser inlet.", "°C", "t_fw", "degC", 2),
        N("TI_301", "Flue gas temperature at stack.", "°F", "t_flue", "degF", 1),
        N("AI_301", "Flue gas O2 (wet).", "%", "o2", "percent", 3),
        N("FI_201", "Feedwater flow.", "m³/h", "q_fw", "m3/h", 3),
        N("FI_401", "Fuel gas flow, normalised to 0 °C and 1.01325 bar.", "Nm³/h", "q_gas", "Nm3/h", 1),
        N("FI_501", "Steam flow.", "kg/h", "m_st", "kg/h", 0),
        N("CI_201", "Feedwater conductivity.", "µS/cm", "cond", "uS/cm", 2),
        N("AI_202", "Feedwater pH.", "pH", "ph", "pH", 2),
        N("ZI_401", "Fuel gas control valve position.", "%", "zv", "percent", 2),
        N("FR_401", "Burner firing rate, % of maximum heat input.", "%", "fr", "percent", 1),
        N("LI_101", "Drum water level relative to normal water level (NWL).", "mm", "lvl", "mm", 1),
    ]
    tg = [
        T("Boiler/PRESSURE.steam", "PRESSURE", "PASCAL", sub="ACTUAL", ref="gauge", sig="p_st", src="PI_101",
          tags=["scale_conversion", "pressure_reference", "unit_spelling"], rat="Steam header gauge pressure in MPa(g).", ctx="Steam header, measured."),
        T("Boiler/PRESSURE.steam_setpoint", "PRESSURE", "PASCAL", sub="COMMANDED", ref="gauge", sig="p_sp", src="PIC_101_SP",
          tags=["setpoint", "scale_conversion", "pressure_reference"], rat="Pressure controller set point in MPa(g).", ctx="Steam header, commanded."),
        T("Feedwater/TEMPERATURE", "TEMPERATURE", "CELSIUS", sig="t_fw", src="TI_201", tags=["identity"],
          rat="Feedwater temperature already in degC.", ctx="Economiser inlet."),
        T("Stack/TEMPERATURE.flue_gas", "TEMPERATURE", "CELSIUS", sig="t_flue", src="TI_301", tags=["offset_conversion"],
          rat="Flue gas temperature in degF.", ctx="Stack flue gas."),
        T("Stack/CONCENTRATION.o2", "CONCENTRATION", "PERCENT", sig="o2", src="AI_301", tags=["identity"],
          rat="Flue O2 in percent.", ctx="Flue gas oxygen."),
        T("Feedwater/FLOW", "FLOW", "LITER/SECOND", sig="q_fw", src="FI_201",
          tags=["scale_conversion", "unit_spelling", "sibling_same_dimension"], rat="m3/h -> L/s (1000/3600); fuel gas Nm3/h is another flow.", ctx="Feedwater."),
        T("Feedwater/CONDUCTIVITY", "CONDUCTIVITY", "SIEMENS/METER", sig="cond", src="CI_201",
          tags=["scale_conversion", "unit_spelling"], rat="uS/cm -> S/m (1e-4).", ctx="Feedwater."),
        T("FuelValve/OPENNESS", "OPENNESS", "PERCENT", sig="zv", src="ZI_401",
          tags=["identity", "sibling_same_dimension"], rat="Valve position %; firing rate % is a different quantity with same unit.", ctx="Fuel gas control valve."),
        T("Furnace/PRESSURE", "PRESSURE", "PASCAL", ref="gauge", sig="p_fur", src="PI_102",
          tags=["scale_conversion", "pressure_reference", "unit_spelling"], rat="Draft gauge reading in inches of water (conventional 249.08891 Pa).", ctx="Furnace."),
        T("Boiler/FILL_HEIGHT", "FILL_HEIGHT", "MILLIMETER", tags=["near_miss_non_match"],
          rat="Drum level is exported only as deviation from NWL; the absolute fill height is unknown.", ctx="Steam drum water."),
        T("Boiler/PRESSURE_ABSOLUTE.steam", "PRESSURE_ABSOLUTE", "PASCAL", tags=["near_miss_non_match", "pressure_reference"],
          rat="Export gives no absolute steam pressure or barometric reference.", ctx="Steam header."),
    ]
    return dict(family="fire-tube steam boiler", sig=sig, aux=aux, cols=cols, tg=tg,
                desc=SYN + "Boiler house DCS trend export; one row per minute, instantaneous values.")


@pair
def s07():
    shape = [0.06 + 0.94 * k / 19.0 if k < 20 else 0.55 for k in range(40)]
    sig = {
        "p_inj": S("pressure (time trace)", "normal", P_ATM + 1.25e8, 0.03e8, n=40, tsd=0.004e8, shape=shape, base=P_ATM,
                   note="40 equidistant samples over fill and pack"),
        "p_hsp": S("pressure", "choice", [P_ATM + 650e5, P_ATM + 700e5], role="commanded"),
        "ct": S("cycle duration", "normal", 38.2, 0.3),
        "it": S("injection duration", "normal", 1.85, 0.04),
        "cool": S("cooling duration", "choice", [22.0]),
        "cush": S("length", "normal", 6.2e-3, 0.3e-3),
        "t_noz": S("temperature", "normal", 273.15 + 290, 1.0),
        "t_a": S("temperature", "normal", 273.15 + 85, 0.8),
        "t_b": S("temperature", "normal", 273.15 + 80, 0.8),
        "fc": S("force", "normal", 180 * 2000 * LB * G0, 2 * 2000 * LB * G0),
        "sw": S("mass", "normal", 0.2465, 0.0012),
    }
    aux = {
        "ts": A("time", "event time (shot start)", start="2026-07-14T06:00:00", dt=38, jitter=1),
        "rec": A("lag", "logging/processing time", ref="ts", lo=40, hi=95),
        "shots": A("seq", "lifetime machine counter", start=1843270, step=1),
        "mshots": A("seq", "counter since mould mount", start=2210, step=1),
        "mold": A("const", "mould id", value="M-0457"),
        "lot": A("const", "material lot", value="LOT 26-0712-PA66"),
        "alarm": A("choice", "code", values=["", "", "", "E107 CUSHION LOW"]),
    }
    cols = [
        X("ShotTime", "timestamp", "Shot start time (UTC).", "ts", "iso_z"),
        X("RecordedAt", "timestamp", "Database insert time (UTC).", "rec", "iso_z"),
        X("ShotCounter", "integer", "Machine shot counter (lifetime, never reset).", "shots"),
        X("MoldShots", "integer", "Shots on this mould since last mould mount.", "mshots"),
        X("MoldID", "string", "Mould identifier.", "mold"),
        X("MatLot", "string", "Material lot.", "lot"),
        X("Alarm", "string", "Active alarm text, empty if none.", "alarm"),
        N("Cycle_s", "Total cycle time.", "s", "ct", "s", 2),
        N("InjTime_s", "Injection (filling) time.", "s", "it", "s", 3),
        N("CoolTime_s", "Cooling time (set).", "s", "cool", "s", 1),
        ARR("P_inj_curve", "Hydraulic injection pressure (gauge), 40 equidistant samples over fill and pack.", "bar g", "p_inj", "bar", 2, ref="gauge"),
        N("P_hold_SP", "Holding pressure set point.", "bar", "p_hsp", "bar", 0, ref="gauge"),
        N("Cushion", "Melt cushion at end of hold.", "mm", "cush", "mm", 3),
        N("T_nozzle", "Nozzle heater zone temperature.", "°C", "t_noz", "degC", 1),
        N("T_mold_A", "Mould temperature, fixed half (A side).", "°C", "t_a", "degC", 2),
        N("T_mold_B", "Mould temperature, moving half (B side).", "°C", "t_b", "degC", 2),
        N("ClampF", "Clamp force (tonnage).", "US tons", "fc", "tonf_us", 2),
        N("ShotWt", "Shot weight, in-line scale.", "g", "sw", "g", 2),
    ]
    tg = [
        T("Injector/PRESSURE.injection", "PRESSURE", "PASCAL", stat="MAXIMUM", ref="gauge", sig="p_inj", src="P_inj_curve",
          tags=["cardinality", "aggregation", "scale_conversion", "pressure_reference"], rat="Peak of the 40-sample gauge pressure trace in bar.", ctx="Injection unit, peak per shot."),
        T("Injector/PRESSURE.hold_setpoint", "PRESSURE", "PASCAL", sub="COMMANDED", ref="gauge", sig="p_hsp", src="P_hold_SP",
          tags=["setpoint", "scale_conversion"], rat="Holding pressure set point, bar (gauge).", ctx="Holding phase, commanded."),
        T("Machine/PROCESS_TIMER.cycle", "PROCESS_TIMER", "SECOND", sig="ct", src="Cycle_s",
          tags=["temporal", "identity", "sibling_same_dimension"], rat="Total cycle time; injection and cooling times are same-unit siblings.", ctx="Machine cycle."),
        T("Machine/CYCLE_COUNT", "CYCLE_COUNT", None, cat="EVENT", dt="integer", aux="shots", tfmt="int", src="ShotCounter",
          ops=[{"op": "identity"}], tags=["identifier", "identity"], rat="Lifetime shot counter; MoldShots resets at mould mount.", ctx="Machine cycles."),
        T("Mold/TEMPERATURE.moving_half", "TEMPERATURE", "CELSIUS", sig="t_b", src="T_mold_B",
          tags=["identity", "sibling_same_dimension"], rat="Moving half is the B side.", ctx="Mould, moving half."),
        T("Mold/TEMPERATURE.setpoint", "TEMPERATURE", "CELSIUS", sub="COMMANDED", tags=["near_miss_non_match", "setpoint"],
          rat="No mould temperature set point exported, only actuals.", ctx="Mould, commanded."),
        T("Clamp/LINEAR_FORCE", "LINEAR_FORCE", "NEWTON", sig="fc", src="ClampF",
          tags=["scale_conversion", "quantity_kind_ambiguity", "unit_spelling"], rat="'US tons' tonnage is short ton-force (2000 lbf = 8896.443 N).", ctx="Clamp unit."),
        T("Injector/MASS.shot", "MASS", "KILOGRAM", sig="sw", src="ShotWt",
          tags=["scale_conversion", "quantity_kind_ambiguity"], rat="Shot 'weight' is mass in grams.", ctx="Shot."),
        T("Injector/POSITION.cushion", "POSITION", "MILLIMETER", sig="cush", src="Cushion", tags=["identity"],
          rat="Cushion is the screw position at end of hold, mm.", ctx="Screw, end of hold."),
        T("Controller/PART_UNIQUE_ID", "PART_UNIQUE_ID", None, cat="EVENT", dt="string", tags=["near_miss_non_match", "identifier"],
          rat="Shots are not serialised; counters are cycle counts, not part identifiers.", ctx="Moulded part."),
        T("Dryer/DEW_POINT", "DEW_POINT", "CELSIUS", tags=["valid_non_match"],
          rat="Resin dryer is not part of this export.", ctx="Resin dryer air."),
    ]
    return dict(family="hydraulic injection moulding machine", sig=sig, aux=aux, cols=cols, tg=tg,
                desc=SYN + "Shot-by-shot process data export from an injection moulding machine; one row per shot.")


@pair
def s08():
    w = [0.22, 0.20, 0.18, 0.16, 0.14, 0.10]
    sig = {
        "t_bath": S("temperature", "normal", 273.15 + 1545, 10.0),
        "t_tap": S("temperature", "normal", 273.15 + 1510, 12.0),
        "e_steps": S("energy per melt step", "normal", 3300 * 3.6e6, 80 * 3.6e6, n=6, tsd=5 * 3.6e6, shape=w, base=0.0,
                     note="energy per melting step 1..6; heat energy = sum"),
        "p_avg": S("active power (heat mean)", "normal", 3.3e6, 0.1e6),
        "f": S("frequency", "normal", 250.0, 4.0),
        "u": S("voltage", "normal", 2800.0, 60.0),
        "t_cwi": S("temperature", "normal", 273.15 + 28, 1.0),
        "t_cwo": S("temperature", "normal", 273.15 + 41, 1.5),
        "q_cw": S("volumetric flow", "normal", 420 / 60000, 10 / 60000),
        "m_ch": S("mass", "normal", 6050.0, 150.0),
        "m_tap": S("mass", "normal", 5900.0, 150.0),
        "dur": S("power-on duration", "normal", 62 * 60.0, 3 * 60.0),
    }
    aux = {
        "ts": A("time", "event time (power on)", start="2026-02-16T03:00:00", dt=5400, jitter=300),
        "te": A("lag", "event time (tap)", ref="ts", lo=3800, hi=4600),
        "hid": A("uniq", "global heat id", fmt="26-{:06d}", start=4120, maxgap=1),
        "hday": A("batchidx", "heat number within day", size=16, offset=3),
        "op": A("choice", "operator badge", values=["B1027", "B1188", "B0954"]),
    }
    cols = [
        X("HeatID", "string", "Heat identifier, unique plant-wide (year + sequence).", "hid"),
        X("HeatNoDay", "integer", "Heat number of the day (restarts at 00:00).", "hday"),
        X("Start", "timestamp", "Power-on time (UTC).", "ts", "iso_z"),
        X("End", "timestamp", "Tap time (UTC).", "te", "iso_z"),
        X("Operator", "string", "Operator badge number.", "op"),
        N("T_bath", "Bath temperature, last immersion measurement before tap.", "°C", "t_bath", "degC", 0),
        N("T_tap", "Temperature in ladle after tap.", "°C", "t_tap", "degC", 0),
        ARR("E_steps", "Energy consumed in each melting step 1..6.", "kWh", "e_steps", "kWh", 2),
        N("P_avg", "Average power over the heat.", "kW", "p_avg", "kW", 1),
        N("f_coil", "Inverter output frequency.", "Hz", "f", "Hz", 1),
        N("U_coil", "Coil voltage.", "V", "u", "V", 0),
        N("Temp_1", "Temperature 1.", "°C", "t_cwi", "degC", 2),
        N("Temp_2", "Temperature 2.", "°C", "t_cwo", "degC", 2),
        N("CW_flow", "Coil cooling water flow.", "l/min", "q_cw", "L/min", 1),
        N("ChargeWt", "Charged weight.", "t", "m_ch", "t", 3),
        N("TapWt", "Tapped weight.", "t", "m_tap", "t", 3),
        N("MeltDur", "Power-on duration of the heat.", "min", "dur", "min", 2),
    ]
    tg = [
        T("Furnace/TEMPERATURE.bath", "TEMPERATURE", "CELSIUS", sig="t_bath", src="T_bath",
          tags=["identity", "sibling_same_dimension"], rat="Bath immersion temperature; ladle (tap) temperature is a sibling.", ctx="Molten bath in crucible."),
        T("Coil/ELECTRICAL_ENERGY", "ELECTRICAL_ENERGY", "WATT_SECOND", view="sum", sig="e_steps", src="E_steps",
          tags=["cardinality", "aggregation", "scale_conversion", "quantity_kind_ambiguity"], rat="Heat energy is the sum of the six per-step kWh values; P_avg is power, not energy.", ctx="Energy per heat."),
        T("Coil/FREQUENCY", "FREQUENCY", "HERTZ", sig="f", src="f_coil", tags=["identity"],
          rat="Inverter output frequency Hz.", ctx="Induction coil supply."),
        T("CoolingWater/FLOW", "FLOW", "LITER/SECOND", sig="q_cw", src="CW_flow",
          tags=["scale_conversion", "unit_spelling"], rat="L/min -> L/s.", ctx="Coil cooling water."),
        T("CoolingWater/TEMPERATURE.outlet", "TEMPERATURE", "CELSIUS", sig="t_cwo", src="Temp_2",
          tags=["undocumented_semantics", "sibling_same_dimension"], rat="Temp_2 is the coil cooling-water outlet in latent truth; the export does not say so.", ctx="Coil cooling water return."),
        T("Furnace/MASS.charge", "MASS", "KILOGRAM", sig="m_ch", src="ChargeWt",
          tags=["scale_conversion", "sibling_same_dimension"], rat="Charged mass in tonnes; tapped mass is a sibling.", ctx="Charge."),
        T("Furnace/PROCESS_TIMER.melt", "PROCESS_TIMER", "SECOND", sig="dur", src="MeltDur",
          tags=["temporal", "scale_conversion"], rat="Power-on duration in minutes -> s.", ctx="Melting."),
        T("Furnace/USER", "USER", None, cat="EVENT", sub="OPERATOR", dt="string", aux="op", tfmt="str", src="Operator",
          ops=[{"op": "identity"}], tags=["identifier", "identity"], rat="Operator badge identifies the responsible operator.", ctx="Furnace operator."),
        T("Furnace/PROCESS_OCCURRENCE_ID", "PROCESS_OCCURRENCE_ID", None, cat="EVENT", dt="string", aux="hid", tfmt="str", src="HeatID",
          ops=[{"op": "identity"}], tags=["identifier", "identity"], rat="HeatID is unique plant-wide; HeatNoDay restarts daily.", ctx="Heat (process occurrence)."),
        T("Coil/AMPERAGE_AC", "AMPERAGE_AC", "AMPERE", tags=["valid_non_match"],
          rat="Coil current is not exported.", ctx="Induction coil."),
        T("Crucible/FILL_LEVEL", "FILL_LEVEL", "PERCENT", tags=["valid_non_match"],
          rat="No crucible level measurement.", ctx="Crucible."),
    ]
    return dict(family="induction melting furnace", sig=sig, aux=aux, cols=cols, tg=tg,
                desc=SYN + "Melt-shop heat report export of a 6 t medium-frequency induction furnace; one row per heat.")


@pair
def s09():
    shape = [math.sin(math.pi * k / 29.0) ** 2 for k in range(30)]
    sig = {
        "force": S("force (stroke trace)", "normal", 3.6e6, 0.1e6, n=30, tsd=0.01e6, shape=shape, base=0.0,
                   note="30 samples over the working stroke"),
        "spm": S("stroke frequency", "normal", 15 / 60.0, 0.3 / 60.0),
        "p_sys": S("pressure", "normal", P_ATM + 210e5, 3e5, note="gauge transmitter; reference not documented"),
        "p_cush": S("pressure", "normal", P_ATM + 95e5, 2e5),
        "t_oil": S("temperature", "normal", 273.15 + 46, 1.5),
        "lvl": S("fill ratio", "normal", 0.72, 0.02),
        "bdc": S("length", "normal", 0.6096, 0.0002),
        "i": S("electric current", "normal", 165.0, 9.0),
        "v_appr": S("linear speed", "normal", 0.35, 0.01),
        "t_hall": S("temperature", "normal", 273.15 + 22, 1.0),
    }
    aux = {
        "ts": A("time", "event time (stroke)", start="2026-09-01T06:00:00", dt=4),
        "shift": A("choice", "label", values=["Early", "Late"]),
        "tot": A("seq", "lifetime press counter", start=9120455, step=1),
        "die": A("seq", "counter since die change", start=311, step=1),
        "did": A("const", "die id", value="D-2231"),
        "ok": A("choice", "flag", values=[True, True, True, True, False]),
    }
    cols = [
        X("epoch", "integer", "Stroke time, Unix epoch seconds.", "ts", "epoch_s"),
        X("StrokeTotal", "integer", "Press stroke counter (lifetime).", "tot"),
        X("DieStrokes", "integer", "Strokes since last die change.", "die"),
        X("DieID", "string", "Die set identifier.", "did"),
        X("PartOK", "boolean", "In-die sensor result for this stroke.", "ok"),
        ARR("Force_kN", "Ram force over the working stroke, sum of 4 corner load cells, 30 samples.", "kN", "force", "kN", 1),
        N("SPM", "Stroking rate.", "spm", "spm", "per_min", 2),
        N("P_sys", "System pressure.", "bar", "p_sys", "bar", 1, ref="gauge"),
        N("P_cush", "Die cushion pressure (gauge).", "bar", "p_cush", "bar", 1, ref="gauge"),
        N("T_oil", "Hydraulic oil temperature in tank.", "°C", "t_oil", "degC", 2),
        N("L_tank", "Hydraulic tank level.", "%", "lvl", "percent", 2),
        N("Ram_BDC", "Ram position at bottom dead centre, measured from upper limit.", "in", "bdc", "in", 4),
        N("I_pump", "Main pump motor current.", "A", "i", "A", 1),
        N("V_appr", "Ram approach (rapid advance) speed.", "mm/s", "v_appr", "mm/s", 1),
        N("T_hall", "Press hall ambient temperature.", "°C", "t_hall", "degC", 1),
        X("Shift", "string", "Shift crew.", "shift"),
    ]
    tg = [
        T("Press/LINEAR_FORCE.peak", "LINEAR_FORCE", "NEWTON", stat="MAXIMUM", sig="force", src="Force_kN",
          tags=["cardinality", "aggregation", "scale_conversion"], rat="Maximum of the 30-sample force trace, kN -> N.", ctx="Ram, peak per stroke."),
        T("Press/LINEAR_FORCE.mean", "LINEAR_FORCE", "NEWTON", stat="AVERAGE", sig="force", src="Force_kN",
          tags=["cardinality", "aggregation", "scale_conversion"], rat="Mean of the force trace, kN -> N.", ctx="Ram, mean over working stroke."),
        T("Press/CYCLE_COUNT", "CYCLE_COUNT", None, cat="EVENT", dt="integer", aux="tot", tfmt="int", src="StrokeTotal",
          ops=[{"op": "identity"}], tags=["identifier", "identity"], rat="Lifetime stroke counter; DieStrokes resets at die change.", ctx="Press strokes."),
        T("Press/FREQUENCY", "FREQUENCY", "HERTZ", sig="spm", src="SPM",
          tags=["quantity_kind_ambiguity", "scale_conversion", "unit_spelling"], rat="Strokes per minute -> Hz (/60).", ctx="Stroking rate."),
        T("Hydraulic/PRESSURE.system", "PRESSURE", "PASCAL", ref="gauge", sig="p_sys", src="P_sys",
          tags=["undocumented_semantics", "pressure_reference", "scale_conversion", "sibling_same_dimension"], rat="System pressure is gauge in latent truth; the export does not state the reference.", ctx="Main hydraulic system."),
        T("Hydraulic/TEMPERATURE.oil", "TEMPERATURE", "CELSIUS", sig="t_oil", src="T_oil", tags=["identity"],
          rat="Oil temperature degC.", ctx="Hydraulic tank."),
        T("Ram/POSITION", "POSITION", "MILLIMETER", sig="bdc", src="Ram_BDC",
          tags=["scale_conversion", "unit_spelling"], rat="Inches -> mm (25.4).", ctx="Ram at bottom dead centre."),
        T("Cushion/PRESSURE", "PRESSURE", "PASCAL", ref="gauge", sig="p_cush", src="P_cush",
          tags=["scale_conversion", "pressure_reference", "sibling_same_dimension"], rat="Die cushion gauge pressure bar.", ctx="Die cushion."),
        T("Press/PART_COUNT.good", "PART_COUNT", None, cat="EVENT", sub="GOOD", dt="integer", tags=["near_miss_non_match", "identifier"],
          rat="Only a per-stroke OK flag exists; no good-part count is exported.", ctx="Good parts."),
        T("Press/WATTAGE", "WATTAGE", "WATT", tags=["near_miss_non_match"],
          rat="Only pump motor current exported; no power.", ctx="Main pump motor."),
    ]
    return dict(family="hydraulic stamping press", sig=sig, aux=aux, cols=cols, tg=tg,
                desc=SYN + "Stroke-level export from a 400 t hydraulic stamping press; one row per stroke.")


@pair
def s10():
    sig = {
        "p_ch": S("pressure", "normal", 0.33, 0.03, note="absolute vacuum"),
        "p_bf": S("pressure", "normal", P_ATM + 1.0e5, 0.05e5),
        "tc": S("temperature", "normal", 273.15 + 1052, 1.5, role="actual"),
        "tov": S("temperature", "normal", 273.15 + 1060, 1.5),
        "tl": S("temperature", "normal", 273.15 + 1040, 3.0),
        "sp": S("temperature", "choice", [273.15 + 1050.0], role="commanded"),
        "ho": S("output ratio", "normal", 0.38, 0.03),
        "fan": S("rotational speed", "normal", 1480 / 60.0, 5 / 60.0),
        "tcw": S("temperature", "normal", 273.15 + 31, 1.0),
        "el": S("elapsed cycle time", "counter", 95 * 60.0, 60.0, 0.0),
        "leak": S("gas throughput", "normal", 4.0e-4, 0.5e-4),
    }
    aux = {
        "ts": A("time", "event time", start="2026-10-05T00:00:00", dt=60),
        "load": A("const", "load (batch) id", value="L26-4471"),
        "rcp": A("const", "recipe", value="HT-17-4PH-H1025"),
        "step": A("choice", "code", values=[4]),
    }
    cols = [
        X("Time", "timestamp", "Sample time (UTC).", "ts", "iso_z"),
        X("LoadNo", "string", "Load (charge) number.", "load"),
        X("Recipe", "string", "Recipe name.", "rcp"),
        X("Step", "integer", "Recipe step number.", "step"),
        N("Elapsed", "Time since cycle start.", "min", "el", "min", 2),
        N("P_chamber", "Chamber vacuum (Pirani / cold-cathode combination gauge).", "Torr", "p_ch", "Torr", 0, ref="absolute", sigfig=4),
        N("P_backfill", "Quench gas reservoir pressure; absolute = gauge + 1.01325 bar.", "bar(ü)", "p_bf", "bar", 4, ref="gauge"),
        N("TC_ctrl", "Hot-zone control thermocouple.", "°C", "tc", "degC", 1),
        N("TC_ovt", "Hot-zone over-temperature thermocouple.", "°C", "tov", "degC", 1),
        N("TC_load", "Workload thermocouple (inserted in part).", "°F", "tl", "degF", 1),
        N("SP_temp", "Temperature set point of control loop.", "°C", "sp", "degC", 0),
        N("HeatOut", "Heating power output.", "%", "ho", "percent", 2),
        N("FanSpd", "Circulation fan speed.", "r/min", "fan", "rpm", 1),
        N("T_cw", "Cooling water return temperature.", "°C", "tcw", "degC", 2),
        N("LeakRate", "Result of last leak-up rate test.", "mbar·l/s", "leak", "mbarL/s", 6),
    ]
    tg = [
        T("Chamber/PRESSURE_ABSOLUTE", "PRESSURE_ABSOLUTE", "PASCAL", ref="absolute", sig="p_ch", src="P_chamber",
          tags=["scale_conversion", "pressure_reference", "unit_spelling"], rat="Vacuum gauges read absolute; Pa = 133.3224*Torr.", ctx="Vacuum chamber."),
        T("QuenchGas/PRESSURE", "PRESSURE", "PASCAL", ref="gauge", sig="p_bf", src="P_backfill",
          tags=["scale_conversion", "pressure_reference", "unit_spelling"], rat="bar(ue) = Ueberdruck = gauge bar.", ctx="Quench gas reservoir."),
        T("QuenchGas/PRESSURE_ABSOLUTE", "PRESSURE_ABSOLUTE", "PASCAL", ref="absolute", sig="p_bf", src="P_backfill",
          tags=["offset_conversion", "pressure_reference"], rat="Documented absolute = gauge + 1.01325 bar; Pa = 1e5*x + 101325.", ctx="Quench gas reservoir."),
        T("HotZone/TEMPERATURE", "TEMPERATURE", "CELSIUS", sub="ACTUAL", sig="tc", src="TC_ctrl",
          tags=["identity", "sibling_same_dimension"], rat="Control thermocouple; over-temperature TC is a sibling.", ctx="Hot zone, control."),
        T("HotZone/TEMPERATURE.setpoint", "TEMPERATURE", "CELSIUS", sub="COMMANDED", sig="sp", src="SP_temp",
          tags=["setpoint", "identity"], rat="Control loop set point.", ctx="Hot zone, commanded."),
        T("Workload/TEMPERATURE", "TEMPERATURE", "CELSIUS", sig="tl", src="TC_load",
          tags=["offset_conversion", "sibling_same_dimension"], rat="Load thermocouple in degF.", ctx="Workload."),
        T("Fan/ROTARY_VELOCITY", "ROTARY_VELOCITY", "REVOLUTION/MINUTE", sig="fan", src="FanSpd",
          tags=["identity", "unit_spelling"], rat="r/min = rpm.", ctx="Circulation fan."),
        T("Furnace/PROCESS_TIMER", "PROCESS_TIMER", "SECOND", sig="el", src="Elapsed",
          tags=["temporal", "scale_conversion"], rat="Elapsed cycle time minutes -> s.", ctx="Heat-treatment cycle."),
        T("Furnace/HUMIDITY_RELATIVE", "HUMIDITY_RELATIVE", "PERCENT", tags=["valid_non_match"],
          rat="No humidity measurement in a vacuum furnace export.", ctx="Furnace."),
        T("Chamber/PRESSURIZATION_RATE", "PRESSURIZATION_RATE", "PASCAL/SECOND", tags=["near_miss_non_match", "quantity_kind_ambiguity"],
          rat="Leak rate is a gas throughput (pressure*volume/time); chamber volume unknown, so not a pressure rise rate.", ctx="Vacuum chamber."),
    ]
    return dict(family="vacuum heat-treatment furnace", sig=sig, aux=aux, cols=cols, tg=tg,
                desc=SYN + "Furnace controller cycle log; one row per minute during a hardening cycle.")


@pair
def s11():
    sig = {
        "dp": S("differential pressure", "normal", 4.2 * 249.08891, 0.3 * 249.08891, ref="differential"),
        "p_duct": S("pressure", "normal", P_ATM - 1850.0, 60.0),
        "p_pulse": S("pressure", "normal", P_ATM + 90 * LB * G0 / INCH ** 2, 0.15e5),
        "n": S("rotational speed", "normal", 1180 / 60.0, 4 / 60.0),
        "f": S("frequency", "normal", 49.5, 0.6),
        "cmd": S("speed demand ratio", "normal", 0.83, 0.02, role="commanded"),
        "i": S("electric current", "normal", 212.0, 7.0),
        "vib": S("vibration velocity RMS", "normal", 2.8e-3, 0.3e-3),
        "t": S("temperature", "normal", 273.15 + 128, 3.0),
        "rh": S("relative humidity", "normal", 0.18, 0.02),
        "dust": S("mass concentration", "normal", 3.1e-6, 0.6e-6),
        "t_out": S("temperature", "normal", 273.15 + 121, 3.0),
    }
    aux = {
        "ts": A("time", "event time", start="2026-11-02T14:00:00", dt=30),
        "pulses": A("mono", "lifetime activation counter", start=551200, lo=0, hi=3),
        "comp": A("choice", "code", values=["C1", "C2", "C3", "C4", "none"]),
        "hop": A("choice", "flag", values=[False, False, False, True]),
    }
    cols = [
        X("ts_utc", "timestamp", "Sample time, UTC (no zone designator).", "ts", "naive_ms"),
        X("PULSES", "integer", "Cleaning pulses fired since commissioning.", "pulses"),
        X("COMPARTMENT", "string", "Compartment currently off-line for cleaning.", "comp"),
        N("DP_BAGS", "Differential pressure across filter bags.", "inH2O", "dp", "inH2O", 3),
        N("P_DUCT", "Inlet duct static pressure, relative to atmosphere.", "Pa", "p_duct", "Pa", 1, ref="gauge"),
        N("P_PULSE", "Pulse-jet compressed air header pressure.", "psig", "p_pulse", "psi", 2, ref="gauge"),
        N("FAN_RPM", "ID fan speed (tachometer).", "RPM", "n", "rpm", 1),
        N("FAN_HZ", "ID fan VFD output frequency.", "Hz", "f", "Hz", 2),
        N("FAN_SPD_CMD", "ID fan speed demand.", "%", "cmd", "percent", 2),
        N("FAN_AMPS", "ID fan motor current.", "A", "i", "A", 1),
        N("FAN_VIB", "ID fan bearing vibration velocity, RMS.", "mm s⁻¹", "vib", "mm/s", 3),
        N("T_IN", "Inlet gas temperature.", "°C", "t", "degC", 2),
        N("T_OUT", "Clean gas temperature after fan.", "°C", "t_out", "degC", 2),
        X("HOPPER_HI", "boolean", "Dust hopper high-level switch.", "hop"),
        N("RH_IN", "Inlet gas relative humidity.", "% r.h.", "rh", "percent", 2),
        N("DUST_OUT", "Outlet dust concentration (triboelectric probe).", "mg/m³", "dust", "mg/m3", 3),
    ]
    tg = [
        T("Fan/ROTARY_VELOCITY", "ROTARY_VELOCITY", "REVOLUTION/MINUTE", sub="ACTUAL", sig="n", src="FAN_RPM", tags=["identity"],
          rat="Tachometer speed rpm; VFD Hz and speed demand % are other quantities.", ctx="ID fan."),
        T("Duct/PRESSURE.static", "PRESSURE", "PASCAL", ref="gauge", sig="p_duct", src="P_DUCT",
          tags=["identity", "pressure_reference"], rat="Static pressure relative to atmosphere, Pa.", ctx="Inlet duct."),
        T("Baghouse/PRESSURE.filter", "PRESSURE", "PASCAL", tags=["near_miss_non_match", "pressure_reference"],
          rat="DP_BAGS is a differential pressure across bags, not a pressure relative to atmosphere.", ctx="Filter compartment."),
        T("PulseAir/PRESSURE", "PRESSURE", "PASCAL", ref="gauge", sig="p_pulse", src="P_PULSE",
          tags=["scale_conversion", "pressure_reference", "unit_spelling"], rat="psig -> Pa.", ctx="Pulse-jet header."),
        T("Fan/VELOCITY.vibration", "VELOCITY", "MILLIMETER/SECOND", stat="ROOT_MEAN_SQUARE", sig="vib", src="FAN_VIB",
          tags=["identity", "unit_spelling"], rat="RMS vibration velocity mm/s.", ctx="ID fan bearing vibration."),
        T("Fan/WATTAGE", "WATTAGE", "WATT", tags=["near_miss_non_match"],
          rat="Only motor current and VFD frequency exported; no power.", ctx="ID fan motor."),
        T("Duct/TEMPERATURE", "TEMPERATURE", "CELSIUS", sig="t", src="T_IN", tags=["identity", "sibling_same_dimension"],
          rat="Inlet gas temperature degC; T_OUT (clean gas after fan) is a same-unit sibling.", ctx="Inlet duct gas."),
        T("Duct/HUMIDITY_RELATIVE", "HUMIDITY_RELATIVE", "PERCENT", sig="rh", src="RH_IN",
          tags=["identity", "unit_spelling"], rat="% r.h. = percent.", ctx="Inlet duct gas."),
        T("Baghouse/CONCENTRATION.dust", "CONCENTRATION", "PERCENT", tags=["near_miss_non_match", "quantity_kind_ambiguity"],
          rat="Dust is a mass concentration (mg/m3), not a component percentage of a mixture.", ctx="Outlet gas."),
        T("Baghouse/ACTIVATION_COUNT", "ACTIVATION_COUNT", None, cat="EVENT", dt="integer", aux="pulses", tfmt="int", src="PULSES",
          ops=[{"op": "identity"}], tags=["identifier", "identity"], rat="Lifetime pulse-valve firings.", ctx="Pulse-jet valves."),
        T("Fan/FREQUENCY", "FREQUENCY", "HERTZ", sig="f", src="FAN_HZ", tags=["identity"],
          rat="VFD output frequency Hz.", ctx="ID fan drive output."),
    ]
    return dict(family="baghouse dust collector with ID fan", sig=sig, aux=aux, cols=cols, tg=tg,
                desc=SYN + "Dust collector PLC log; one row every 30 s.")


@pair
def s12():
    sig = {
        "n": S("rotational speed", "normal", 25.0, 0.025),
        "f": S("frequency", "normal", 50.0, 0.05),
        "u": S("voltage (AC rms)", "normal", 400.0, 2.0),
        "i": S("electric current (3-phase mean)", "normal", 720.0, 30.0),
        "p": S("active power", "normal", 450e3, 20e3),
        "s": S("apparent power", "normal", 520e3, 20e3),
        "q": S("reactive power", "normal", 255e3, 12e3),
        "pf": S("power factor", "normal", 0.87, 0.02),
        "fuel": S("volumetric flow", "normal", 115 / 3.6e6, 6 / 3.6e6),
        "lvl": S("fill ratio", "normal", 0.64, 0.03),
        "t_cool": S("temperature", "normal", 273.15 + 86, 1.5),
        "t_exh": S("temperature (per cylinder)", "normal", 273.15 + 470, 10.0, n=12, tsd=12.0),
        "p_oil": S("pressure", "normal", P_ATM + 420e3, 12e3, note="gauge sender; reference not documented"),
        "vb": S("voltage (DC)", "normal", 27.4, 0.2),
        "hrs": S("operating time", "counter", 8812 * 3600.0, 60.0, 0.0),
    }
    aux = {
        "ts": A("time", "event time", start="2026-12-01T00:00:00", dt=60),
        "gs": A("const", "asset tag", value="DG-03"),
    }
    cols = [
        X("RecTime", "integer", "Record time, ms since 1970-01-01 UTC.", "ts", "epoch_ms"),
        X("GenSet", "string", "Generating set tag.", "gs"),
        N("EngSpd", "Engine speed.", "rpm", "n", "rpm", 1),
        N("GenFreq", "Generator frequency.", "Hz", "f", "Hz", 3),
        N("GenV_LL", "Generator voltage, line-to-line average.", "V", "u", "V", 1),
        N("GenI_avg", "Generator current, average of 3 phases.", "A", "i", "A", 1),
        N("GenP", "Active power.", "kW", "p", "kW", 2),
        N("GenS", "Apparent power.", "kVA", "s", "kVA", 2),
        N("GenQ", "Reactive power.", "kvar", "q", "kvar", 2),
        N("PF", "Power factor (cos φ).", None, "pf", "fraction", 4),
        N("FuelRate", "Fuel consumption rate.", "L/h", "fuel", "L/h", 2),
        N("FuelLvl", "Day tank level.", "%", "lvl", "percent", 1),
        N("T_cool", "Engine coolant temperature.", "°F", "t_cool", "degF", 1),
        ARR("T_exh", "Exhaust gas temperature per cylinder A1..A6, B1..B6.", "°C", "t_exh", "degC", 1),
        N("P_oil", "Lube oil pressure.", "kPa", "p_oil", "kPa", 1, ref="gauge"),
        N("V_batt", "Starter battery voltage.", "V DC", "vb", "Vdc", 2),
        N("RunHrs", "Engine hours.", "h", "hrs", "h", 2),
    ]
    tg = [
        T("Engine/ROTARY_VELOCITY", "ROTARY_VELOCITY", "REVOLUTION/MINUTE", sub="ACTUAL", sig="n", src="EngSpd", tags=["identity"],
          rat="Engine speed rpm.", ctx="Engine crankshaft."),
        T("Generator/FREQUENCY", "FREQUENCY", "HERTZ", sig="f", src="GenFreq", tags=["identity"],
          rat="Generator output frequency.", ctx="Generator output."),
        T("Generator/VOLT_AMPERE", "VOLT_AMPERE", "VOLT_AMPERE", sig="s", src="GenS",
          tags=["scale_conversion", "sibling_same_dimension"], rat="Apparent power kVA -> VA; kW and kvar are same-dimension siblings.", ctx="Generator output."),
        T("Generator/WATTAGE", "WATTAGE", "WATT", sig="p", src="GenP",
          tags=["scale_conversion", "sibling_same_dimension"], rat="Active power kW -> W.", ctx="Generator output."),
        T("Generator/POWER_FACTOR", "POWER_FACTOR", "PERCENT", sig="pf", src="PF",
          tags=["quantity_kind_ambiguity", "scale_conversion"], rat="cos phi is a 0..1 fraction; percent = 100*x.", ctx="Generator output."),
        T("Engine/FLOW.fuel", "FLOW", "LITER/SECOND", sig="fuel", src="FuelRate",
          tags=["scale_conversion", "unit_spelling"], rat="L/h -> L/s.", ctx="Engine fuel supply."),
        T("Engine/TEMPERATURE.exhaust", "TEMPERATURE", "CELSIUS", stat="AVERAGE", sig="t_exh", src="T_exh",
          tags=["cardinality", "aggregation"], rat="Mean over the 12 cylinder exhaust temperatures.", ctx="Exhaust, mean of cylinders."),
        T("Engine/PRESSURE.oil", "PRESSURE", "PASCAL", ref="gauge", sig="p_oil", src="P_oil",
          tags=["undocumented_semantics", "pressure_reference", "scale_conversion"], rat="Oil pressure sender is gauge in latent truth; export does not say so.", ctx="Lube oil gallery."),
        T("Engine/TEMPERATURE.coolant", "TEMPERATURE", "CELSIUS", sig="t_cool", src="T_cool",
          tags=["offset_conversion", "sibling_same_dimension"], rat="Coolant temperature in degF.", ctx="Engine coolant."),
        T("Generator/VOLTAGE_DC", "VOLTAGE_DC", "VOLT", tags=["near_miss_non_match"],
          rat="Only the starter battery DC voltage exists; the generator output is AC.", ctx="Generator output."),
        T("Generator/AMPERAGE_AC.max", "AMPERAGE_AC", "AMPERE", stat="MAXIMUM", tags=["near_miss_non_match", "aggregation"],
          rat="Only the 3-phase average current is exported.", ctx="Generator output, maximum."),
        T("Engine/TORQUE", "TORQUE", "NEWTON_METER", tags=["near_miss_non_match"],
          rat="No torque signal; it cannot be read from a single column.", ctx="Engine crankshaft."),
    ]
    return dict(family="diesel generating set", sig=sig, aux=aux, cols=cols, tg=tg,
                desc=SYN + "Genset controller Modbus log; one row per minute.")


# in/s velocity unit used by S_04 vibration
U["in_s"] = ("vel", INCH, 0.0)
U["usgal"] = ("vol", USGAL, 0.0)
READ["usgal"] = "US gallon"
READ["in_s"] = "inch per second"
READ["J"] = "joule"
READ["mbarL/s"] = "millibar litre per second"
READ["Nm3/h"] = "normal cubic metre per hour"


# ---------------------------------------------------------------------------------------
# MTConnect definitions (from the allowed XSD / sample-type table)
# ---------------------------------------------------------------------------------------
def _clean(s):
    s = re.sub(r"\{\{\w+\(([^)]*)\)\}\}", r"\1", s)
    s = s.replace("&apos;", "'").replace("&quot;", '"').replace("&amp;", "&")
    return re.sub(r"\s+", " ", s).strip()


def load_mtc():
    import csv
    sample = {}
    with open(CSV, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            sample[r["type"]] = (r["units"], _clean(r["definition"]))
    xsd = open(XSD, encoding="utf-8").read()
    m = re.search(r"<xs:simpleType name='DataItemEnumEnum'>(.*?)</xs:simpleType>", xsd, re.S)
    defs = {}
    for v, d in re.findall(r"<xs:enumeration value='([A-Z0-9_]+)'>\s*<xs:annotation>\s*<xs:documentation>(.*?)</xs:documentation>", m.group(1), re.S):
        defs.setdefault(v, _clean(d))
    return sample, defs


# ---------------------------------------------------------------------------------------
# simulation
# ---------------------------------------------------------------------------------------
def sim_signal(s, rng):
    g = s["gen"]
    if g == "normal":
        mean, sd = s["args"]
        v = mean + sd * rng.standard_normal(N_ROWS)
        if "lo" in s or "hi" in s:
            v = np.clip(v, s.get("lo", -np.inf), s.get("hi", np.inf))
    elif g == "choice":
        v = np.array(s["args"][0], dtype=float)[rng.integers(0, len(s["args"][0]), N_ROWS)]
    elif g == "counter":
        start, inc, incsd = s["args"]
        incs = inc + incsd * np.abs(rng.standard_normal(N_ROWS))
        v = start + np.cumsum(incs)
    else:
        raise ValueError(g)
    if s["n"] is None:
        return v, None
    n = s["n"]
    noise = s["tsd"] * rng.standard_normal((N_ROWS, n))
    if s["shape"] is not None:
        base = s.get("base", 0.0)
        shape = np.array(s["shape"])
        tr = base + (v[:, None] - base) * shape[None, :] + noise
    else:
        prof = np.array(s["profile"]) if s["profile"] is not None else np.zeros(n)
        tr = v[:, None] + prof[None, :] + noise
    return v, tr


def sim_aux(a, rng, vals):
    k = a["kind"]
    if k == "time":
        t0 = _dt.datetime.fromisoformat(a["start"]).replace(tzinfo=_dt.timezone.utc)
        jit = a.get("jitter", 0)
        out, t = [], t0
        for i in range(N_ROWS):
            out.append(t)
            t = t + _dt.timedelta(seconds=a["dt"] + (int(rng.integers(-jit, jit + 1)) if jit else 0))
        return out
    if k == "lag":
        return [x + _dt.timedelta(seconds=int(rng.integers(a["lo"], a["hi"] + 1))) for x in vals[a["ref"]]]
    if k == "const":
        return [a["value"]] * N_ROWS
    if k == "seq":
        return [a["start"] + i * a["step"] for i in range(N_ROWS)]
    if k == "batchidx":
        return [((a["offset"] + i) % a["size"]) + 1 for i in range(N_ROWS)]
    if k == "uniq":
        c, out = a["start"], []
        for _ in range(N_ROWS):
            c += int(rng.integers(1, a["maxgap"] + 1))
            out.append(a["fmt"].format(c))
        return out
    if k == "mono":
        c, out = a["start"], []
        for _ in range(N_ROWS):
            c += int(rng.integers(a["lo"], a["hi"] + 1))
            out.append(c)
        return out
    if k == "choice":
        vs = a["values"]
        return [vs[int(rng.integers(0, len(vs)))] for _ in range(N_ROWS)]
    raise ValueError(k)


def fmt_aux(v, fmt):
    if fmt is None or fmt in ("str", "int"):
        if isinstance(v, (bool, np.bool_)):
            return bool(v)
        if isinstance(v, (int, np.integer)):
            return int(v)
        return v
    if fmt == "iso_z":
        return v.astimezone(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if fmt.startswith("iso_off:"):
        tz = _dt.timezone(_dt.timedelta(minutes=int(fmt.split(":")[1])))
        return v.astimezone(tz).isoformat()
    if fmt.startswith("naive_local:"):
        tz = _dt.timezone(_dt.timedelta(minutes=int(fmt.split(":")[1])))
        return v.astimezone(tz).strftime("%Y-%m-%d %H:%M:%S")
    if fmt == "naive_ms":
        return v.astimezone(_dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S.000")
    if fmt == "epoch_ms":
        return int(round(v.timestamp() * 1000))
    if fmt == "epoch_s":
        return int(round(v.timestamp()))
    raise ValueError(fmt)


def shift(ref):
    return P_ATM if ref == "gauge" else 0.0


def view_val(v, tr, view, r):
    if view == "inst":
        return float(tr[r, -1]) if tr is not None else float(v[r])
    if view == "mean":
        return float(tr[r].mean())
    if view == "max":
        return float(tr[r].max())
    if view == "min":
        return float(tr[r].min())
    if view == "sum":
        return float(tr[r].sum())
    raise ValueError(view)


def to_unit(si, u, ref):
    _, a, b = U[u]
    return (si - shift(ref) - b) / a


def rnd(x, c):
    if c.get("sigfig"):
        return float(f"{x:.{c['sigfig']}g}")
    if c["dt"] == "integer":
        return int(round(x))
    y = round(x, c["dec"])
    return float(y)


def target_view(t, sigspec):
    if t["view"]:
        return t["view"]
    if sigspec["n"] is not None:
        return STAT_VIEW.get(t["stat"], "inst") if t["stat"] else "inst"
    return "inst"


def build_pair(idx, spec, sample, defs):
    pid = f"S_{idx:02d}"
    rng = np.random.default_rng([SEED, idx])
    sigvals = {k: sim_signal(s, rng) for k, s in spec["sig"].items()}
    auxvals = {}
    for k, a in spec["aux"].items():
        auxvals[k] = sim_aux(a, rng, auxvals)
    cols = {c["name"]: c for c in spec["cols"]}
    assert len(cols) == len(spec["cols"]), pid

    # ---- render rows
    rows = []
    for r in range(N_ROWS):
        row = {}
        for c in spec["cols"]:
            if "aux" in c:
                row[c["name"]] = fmt_aux(auxvals[c["aux"]][r], c["fmt"])
                continue
            v, tr = sigvals[c["sig"]]
            if c["view"] == "array":
                row[c["name"]] = [rnd(to_unit(float(x), c["u"], c["ref"]), c) for x in tr[r]]
            else:
                row[c["name"]] = rnd(to_unit(view_val(v, tr, c["view"], r), c["u"], c["ref"]), c)
        rows.append(row)

    # ---- source schema
    sattrs = []
    for c in spec["cols"]:
        d = {"name": c["name"], "datatype": c["dt"], "description": c["desc"]}
        if c.get("unit"):
            d["unit"] = c["unit"]
        if c.get("view") == "array":
            d["structure"] = f"array[{spec['sig'][c['sig']]['n']}]"
            d["sample_values"] = [rows[r][c["name"]] for r in range(3)]
        else:
            d["sample_values"] = [rows[r][c["name"]] for r in range(N_SAMPLE)]
        sattrs.append(d)
    n_src = len(sattrs)
    assert 15 <= n_src <= 25, (pid, n_src)

    # ---- targets, reference, latent truth
    tattrs, ref, latent = [], {}, {}
    for t in spec["tg"]:
        typ = t["type"]
        if t["cat"] == "SAMPLE":
            dflt_unit, dfn = sample[typ]
            assert t["unit"] == dflt_unit, (pid, t["name"], t["unit"], dflt_unit)
        else:
            dfn = defs[typ]
        ta = {"name": t["name"], "category": t["cat"], "type": typ}
        if t["sub"]:
            ta["subtype"] = t["sub"]
        if t["stat"]:
            ta["statistic"] = t["stat"]
        if t["unit"]:
            ta["unit"] = t["unit"]
        ta["datatype"] = t["dt"]
        desc = dfn[0].upper() + dfn[1:]
        ta["description"] = f"{desc} Component: {t['name'].split('/')[0]} ({t['ctx'].rstrip('.')})."
        tattrs.append(ta)

        entry = {"sources": [], "src_unit": None, "reduce": None, "ops": None,
                 "target_unit": t["unit"], "status": "synthetic", "tags": t["tags"], "rationale": t["rat"]}
        if t["src"] is None:
            assert any(x in t["tags"] for x in ("valid_non_match", "near_miss_non_match")), t["name"]
            ref[t["name"]] = entry
            continue
        c = cols[t["src"]]
        entry["sources"] = [c["name"]]
        if t["aux"] is not None:
            assert c["aux"] == t["aux"], (pid, t["name"])
            entry["src_unit"] = "none (identifier/label)" if t["dt"] != "timestamp" else "ISO 8601 UTC timestamp"
            entry["ops"] = t["ops"]
            latent[t["name"]] = [fmt_aux(auxvals[t["aux"]][r], t["tfmt"]) for r in range(N_SAMPLE, N_ROWS)]
            ref[t["name"]] = entry
            continue
        assert c["sig"] == t["sig"], (pid, t["name"])
        sspec = spec["sig"][t["sig"]]
        tview = target_view(t, sspec)
        if c["view"] == "array":
            reduce = {"inst": "last", "mean": "mean", "max": "max", "min": "min", "sum": "sum"}[tview]
        else:
            assert c["view"] == tview, (pid, t["name"], c["view"], tview)
            reduce = None
        tu = TYPE_UNIT_OVERRIDE.get(typ, MTC_UNIT[t["unit"]])
        ds, a_s, b_s = U[c["u"]]
        dt_, a_t, b_t = U[tu]
        assert ds == dt_, (pid, t["name"], ds, dt_)
        a = a_s / a_t
        b = (b_s + shift(c["ref"]) - shift(t["ref"]) - b_t) / a_t
        if reduce == "sum":
            assert b == 0.0
        if abs(a - 1.0) < 1e-12 and abs(b) < 1e-9:
            ops = [{"op": "identity"}]
        else:
            ops = [{"op": "linear", "scale": a, "offset": b}]
        entry["reduce"] = reduce
        entry["ops"] = ops
        entry["src_unit"] = READ.get(c["u"], c["u"]) + (f" ({c['ref']})" if c["ref"] else "")
        v, tr = sigvals[t["sig"]]
        latent[t["name"]] = [to_unit(view_val(v, tr, tview, r), tu, t["ref"]) for r in range(N_SAMPLE, N_ROWS)]
        ref[t["name"]] = entry
    assert 8 <= len(tattrs) <= 12, (pid, len(tattrs))

    doc = {"pair_id": pid, "dataset": "S", "family": spec["family"], "split": "fresh", "lexicon": "fresh",
           "source": {"schema_id": f"{pid}_source", "role": "source", "family": spec["family"],
                      "description": spec["desc"], "attributes": sattrs},
           "target": {"schema_id": f"{pid}_target", "role": "target", "family": spec["family"],
                      "description": "MTConnect 2.7 device information model (synthetic selection of standard DataItem types).",
                      "attributes": tattrs}}
    world = {"family": spec["family"], "seed": [SEED, idx], "p_atm_pa": P_ATM,
             "signals": {k: {kk: vv for kk, vv in s.items() if kk not in ("shape", "profile")} for k, s in spec["sig"].items()},
             "aux": spec["aux"],
             "bindings": {c["name"]: ({"aux": c["aux"], "format": c["fmt"]} if "aux" in c else
                                      {"signal": c["sig"], "unit_key": c["u"], "view": c["view"], "reference": c["ref"]})
                          for c in spec["cols"]}}
    return pid, doc, rows[N_SAMPLE:], ref, latent, world


def main():
    sample, defs = load_mtc()
    proc = os.path.join(OUT, "processed")
    os.makedirs(proc, exist_ok=True)
    reference, latent_all, world_all = {}, {}, {}
    for i, fn in enumerate(PAIRS, start=1):
        pid, doc, inst, ref, latent, world = build_pair(i, fn(), sample, defs)
        with open(os.path.join(proc, f"{pid}.json"), "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=1, ensure_ascii=False)
        with open(os.path.join(proc, f"{pid}_instances.json"), "w", encoding="utf-8") as fh:
            json.dump(inst, fh, indent=1, ensure_ascii=False)
        reference[pid], latent_all[pid], world_all[pid] = ref, latent, world
    with open(os.path.join(OUT, "reference.json"), "w", encoding="utf-8") as fh:
        json.dump(reference, fh, indent=1, ensure_ascii=False)
    with open(os.path.join(HERE, "latent_truth.json"), "w", encoding="utf-8") as fh:
        json.dump({"seed": SEED, "note": "latent target values for instance rows 0..24, computed from un-rounded latent signals",
                   "values": latent_all}, fh, indent=1, ensure_ascii=False)
    with open(os.path.join(HERE, "latent_world.json"), "w", encoding="utf-8") as fh:
        json.dump({"seed": SEED, "pairs": world_all}, fh, indent=1, ensure_ascii=False, default=str)
    # summary
    from collections import Counter
    tags, n, nm = Counter(), 0, 0
    for pid, ref in reference.items():
        for e in ref.values():
            n += 1
            nm += not e["sources"]
            tags.update(e["tags"])
    print(f"pairs={len(reference)} decisions={n} non_matches={nm} ({nm / n:.1%})")
    for k, v in sorted(tags.items(), key=lambda x: -x[1]):
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
