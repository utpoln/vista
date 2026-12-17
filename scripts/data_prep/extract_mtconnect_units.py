"""Extract MTConnect Sample DataItem types with their standard units and definitions
from the MTConnect SysML model (mtconnect/mtconnect_sysml_model) and the 2.7 XSD.
Output: data/processed/mtconnect_sample_types.csv"""
import re, csv, sys, xml.etree.ElementTree as ET
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT/"data/raw/mtconnect"
XMI = "http://www.omg.org/spec/XMI/20131001"
tree = ET.parse(RAW/"MTConnectSysMLModel.xml")
ids = {}
for el in tree.iter():
    i = el.get(f"{{{XMI}}}id")
    if i: ids[i] = el
# UnitEnum literals: name by id
lit = {i: e.get("name") for i, e in ids.items() if e.get(f"{{{XMI}}}type") == "uml:EnumerationLiteral"}
lit_doc = {}
for i, e in ids.items():
    if e.get(f"{{{XMI}}}type") == "uml:EnumerationLiteral":
        c = e.find("ownedComment")
        lit_doc[i] = c.get("body") if c is not None else ""
# SampleEnum definitions from XSD
xsd = (RAW/"MTConnectDevices_2.7.xsd").read_text()
defs = dict((m.group(1), " ".join(m.group(2).split())) for m in re.finditer(
    r"<xs:enumeration value='([A-Z0-9_]+)'>\s*<xs:annotation>\s*<xs:documentation>(.*?)</xs:documentation>", xsd, re.S))
rows = []
for i, e in ids.items():
    if e.get(f"{{{XMI}}}type") != "uml:Class": continue
    c = e.find("ownedComment")
    m = re.match(r"\{\{def\(SampleEnum::([A-Z0-9_]+)\)\}\}", c.get("body", "")) if c is not None else None
    if m:
        t = m.group(1)
    else:  # classes documented in prose: derive enum name from CamelCase class name
        nm = e.get("name") or ""
        t = re.sub(r"(?<!^)(?=[A-Z])", "_", nm).upper()
        if t not in defs: continue
    unit = ""
    for a in e.findall("ownedAttribute"):
        if a.get("name") == "units":
            dv = a.find("defaultValue")
            if dv is not None: unit = lit.get(dv.get("instance"), "")
    if not unit: continue  # keep only typed SAMPLE classes that declare standard units
    rows.append({"type": t, "units": unit, "definition": defs.get(t, "")})
seen = {}
for r in rows: seen.setdefault(r["type"], r)
rows = list(seen.values())
rows.sort(key=lambda r: r["type"])
out = ROOT/"data/processed/mtconnect_sample_types.csv"
with open(out, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["type", "units", "definition"]); w.writeheader(); w.writerows(rows)
print(len(rows), "sample types ->", out)
