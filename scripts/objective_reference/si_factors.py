"""SI / accepted-unit conversion factors written out from their definitions (proposed Amendment 2, evidence E3).

Each entry: key -> (source unit as Pint string, target unit as Pint string, scale, offset, derivation).
Target value = scale * source value + offset. Every factor is cross-checked against Pint by
build_objective_reference.py (check C2). Definitions: BIPM SI Brochure, 9th ed. (2019), Table 8 (non-SI units accepted
for use with the SI: hour, minute, litre, bar, degree); NIST SP 811 (2008), Appendix B (international foot = 0.3048 m
exactly; degree Fahrenheit).
"""
CONV = {
    "id":            (None, None, 1.0, 0.0, "same unit as the target; identity"),
    "bar->Pa":       ("bar", "pascal", 1e5, 0.0, "1 bar = 10^5 Pa (SI Brochure Table 8)"),
    "mbar->Pa":      ("millibar", "pascal", 1e2, 0.0, "1 mbar = 10^-3 bar = 10^2 Pa"),
    "degF->degC":    ("degF", "degC", 5 / 9, -160 / 9, "t/°C = (t/°F - 32) * 5/9 (NIST SP 811 B.9)"),
    "K->degC":       ("kelvin", "degC", 1.0, -273.15, "t/°C = T/K - 273.15 (SI Brochure 2.3.1)"),
    "degR->degC":    ("degR", "degC", 5 / 9, -273.15, "T/K = (5/9) T/°R; t/°C = T/K - 273.15"),
    "kW->W":         ("kilowatt", "watt", 1e3, 0.0, "k = 10^3"),
    "MW->W":         ("megawatt", "watt", 1e6, 0.0, "M = 10^6"),
    "kWh->Ws":       ("kilowatt_hour", "watt * second", 3.6e6, 0.0, "1 h = 3600 s; 1 kWh = 10^3 W * 3600 s"),
    "MWh->Ws":       ("megawatt_hour", "watt * second", 3.6e9, 0.0, "1 MWh = 10^6 W * 3600 s"),
    "kvar->var":     ("kilovolt_ampere", "volt_ampere", 1e3, 0.0, "k = 10^3 (var has the dimension of VA)"),
    "kVA->VA":       ("kilovolt_ampere", "volt_ampere", 1e3, 0.0, "k = 10^3"),
    "kNm->Nm":       ("kilonewton * meter", "newton * meter", 1e3, 0.0, "k = 10^3"),
    "rev/s->rpm":    ("revolution / second", "revolution / minute", 60.0, 0.0, "1 min = 60 s"),
    "l/h->L/s":      ("liter / hour", "liter / second", 1 / 3600, 0.0, "1 h = 3600 s"),
    "L/min->L/s":    ("liter / minute", "liter / second", 1 / 60, 0.0, "1 min = 60 s"),
    "m3/s->L/s":     ("meter**3 / second", "liter / second", 1e3, 0.0, "1 L = 10^-3 m^3"),
    "m3/h->L/s":     ("meter**3 / hour", "liter / second", 1e3 / 3600, 0.0, "1 L = 10^-3 m^3; 1 h = 3600 s"),
    "mm/min->mm/s":  ("millimeter / minute", "millimeter / second", 1 / 60, 0.0, "1 min = 60 s"),
    "CFM->L/s":      ("foot**3 / minute", "liter / second", 0.3048 ** 3 * 1e3 / 60, 0.0,
                      "1 ft = 0.3048 m exactly; 1 L = 10^-3 m^3; 1 min = 60 s"),
    "m->mm":         ("meter", "millimeter", 1e3, 0.0, "m = 10^3 mm"),
    "m3->mL":        ("meter**3", "milliliter", 1e6, 0.0, "1 m^3 = 10^3 L = 10^6 mL"),
    "kg/m3->mg/mm3": ("kilogram / meter**3", "milligram / millimeter**3", 1e-3, 0.0, "10^6 mg / 10^9 mm^3"),
    "frac->%":       ("dimensionless", "percent", 100.0, 0.0, "1 = 100 %"),
    "psi->Pa":       ("psi", "pascal", 6894.757293168361, 0.0, "1 lbf/in^2; lb = 0.45359237 kg, in = 0.0254 m, g_n = 9.80665 m/s^2"),
}
