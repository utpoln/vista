"""Download the public raw files of dataset I (12 families) into data/fresh/industrial/raw/ (git-ignored).

The processed pairs are then rebuilt with   python scripts/data_prep/build_fresh_industrial.py
and can be compared with final_validation/FRESH_DATA_CHECKSUMS.sha256. The raw downloads are checked against
data/fresh/industrial/RAW_CHECKSUMS.sha256 (a provider may revise a file; a mismatch is reported, not hidden).

This script exists so that the processed files need not be redistributed where the licence is share-alike or unclear
(SKAB: GPL-3.0 repository; HAI: CC BY-SA 4.0 / CC BY 4.0 stated inconsistently; Soliterm: CC BY-SA 4.0).

Requirements: Python >= 3.10, pandas + pyarrow (3W Parquet -> CSV), pdftotext (poppler) for the PDF documentation.
Large files: Kelmarsh 2021 SCADA (~225 MB), Kelmarsh PMU (~69 MB), LBNL FCU zip (~531 MB). PRONTO and PreDist members
are read from the remote zip with HTTP range requests (the full archives are 1.7 GB / 267 MB).

usage: python scripts/data_prep/fetch_fresh_industrial_raw.py [--only FAMILY ...] [--verify-only]
"""
from __future__ import annotations

import argparse
import hashlib
import io
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data/fresh/industrial/raw"
SUMS = ROOT / "data/fresh/industrial/RAW_CHECKSUMS.sha256"
UA = {"User-Agent": "research-data-fetch/1.0"}
Z = "https://zenodo.org/records"

FILES = {   # family -> [(local path, url)]
    "skab": [("skab/README.md", "https://raw.githubusercontent.com/waico/SKAB/master/README.md"),
             ("skab/LICENSE", "https://raw.githubusercontent.com/waico/SKAB/master/LICENSE"),
             ("skab/valve1_0.csv", "https://raw.githubusercontent.com/waico/SKAB/master/data/valve1/0.csv")],
    "cira": [("cira_pump/A_2024-04-10.csv", f"{Z}/15301820/files/A_2024-04-10.csv?download=1"),
             ("cira_pump/README.md", f"{Z}/15301820/files/README.md?download=1"),
             ("cira_pump/zenodo_record.json", "https://zenodo.org/api/records/15301820")],
    "kelmarsh": [(f"kelmarsh/{f}", f"{Z}/5841834/files/{f}?download=1") for f in
                 ("Kelmarsh_SCADA_2021_3087.zip", "Kelmarsh_Grid_3088.zip", "Kelmarsh_PMU_3089.zip",
                  "Kelmarsh_WT_dataSignalMapping.csv")] + [("kelmarsh/zenodo_record.json", "https://zenodo.org/api/records/5841834")],
    "lbnl": [("lbnl/LBNL_FDD_Data_Sets_FCU.zip", "https://fdddata.lbl.gov/data/Simulated_LBNL_FDD_Data_Sets_FCU/LBNL_FDD_Data_Sets_FCU.zip"),
             ("lbnl/FCU_inventory.pdf", "https://data.openei.org/files/5763/Inventory%20of%20LBNL%20FDD%20Data%20Sets_FCU.pdf")],
    "3w": [("3w/3w_dataset.ini", "https://raw.githubusercontent.com/petrobras/3W/main/dataset/dataset.ini"),
           ("3w/README.md", "https://raw.githubusercontent.com/petrobras/3W/main/README.md"),
           ("3w/WELL-00001_20170201010207.parquet", "https://raw.githubusercontent.com/petrobras/3W/main/dataset/0/WELL-00001_20170201010207.parquet")],
    "pronto": [("pronto/pronto_report.pdf", f"{Z}/1341583/files/Multiphase%20flow%20facility%20case%20study%20technical%20report.pdf?download=1"),
               ("pronto/zenodo_record.json", "https://zenodo.org/api/records/1341583")],
    "hai": [("hai/hai_tech.pdf", "https://github.com/icsdataset/hai/raw/master/hai_dataset_technical_details.pdf"),
            ("hai/README.md", "https://raw.githubusercontent.com/icsdataset/hai/master/README.md"),
            ("hai/train1.csv.gz", "https://raw.githubusercontent.com/icsdataset/hai/master/hai-21.03/train1.csv.gz")],
    "predist": [("predist/README.md", f"{Z}/17522255/files/README.md?download=1"),
                ("predist/zenodo_record.json", "https://zenodo.org/api/records/17522255")],
    "cfaa": [("cfaa_machine_tool/CNCVariables6to8November2024.xlsx", f"{Z}/16579804/files/CNCVariables6to8November2024.xlsx?download=1"),
             ("cfaa_machine_tool/zenodo_record.json", "https://zenodo.org/api/records/16579804")],
    "soliterm": [("soliterm/Izmir__parameters.json", f"{Z}/18798441/files/Izmir__parameters.json?download=1"),
                 ("soliterm/data_edited.csv", f"{Z}/18798441/files/data_edited.csv?download=1"),
                 ("soliterm/zenodo_record.json", "https://zenodo.org/api/records/18798441")],
}
ZIP_MEMBERS = {   # family -> [(local path, remote zip url, member)]
    "pronto": [("pronto/0912Testday4.csv", f"{Z}/1341583/files/PRONTO%20benchmark%20case%20study.zip?download=1",
                "PRONTO benchmark case study/C0 Normal and Slugging conditions/Test10/Process Data/0912Testday4.csv")],
    "predist": [(f"predist/{m.split('/')[-1]}", f"{Z}/17522255/files/predist_dataset.zip?download=1", m)
                for m in ("manufacturer 1/feature_descriptions.csv", "manufacturer 1/operational_data/substation_1.csv")],
}
PDFTEXT = {"lbnl/FCU_inventory.pdf": "lbnl/FCU_inventory.txt", "pronto/pronto_report.pdf": "pronto/report.txt",
           "hai/hai_tech.pdf": "hai/hai_tech.txt"}


class HttpFile(io.RawIOBase):
    """Seekable read-only view of a remote file through HTTP Range requests."""
    def __init__(self, url):
        self.url, self.pos = url, 0
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD", headers=UA), timeout=60) as r:
            self.size = int(r.headers["Content-Length"])

    def seekable(self): return True
    def readable(self): return True
    def tell(self): return self.pos

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else (self.pos + off if whence == 1 else self.size + off)
        return self.pos

    def readinto(self, b):
        if self.pos >= self.size:
            return 0
        end = min(self.pos + len(b), self.size) - 1
        req = urllib.request.Request(self.url, headers={**UA, "Range": f"bytes={self.pos}-{end}"})
        with urllib.request.urlopen(req, timeout=300) as r:
            d = r.read()
        b[:len(d)] = d
        self.pos += len(d)
        return len(d)


def get(url: str, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(dst.suffix + ".part")
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=600) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    tmp.replace(dst)


def member(url: str, name: str, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    z = zipfile.ZipFile(io.BufferedReader(HttpFile(url), buffer_size=1 << 20))
    with z.open(name) as src, open(dst, "wb") as f:
        shutil.copyfileobj(src, f, 1 << 20)


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def verify() -> int:
    bad = 0
    for line in SUMS.read_text().splitlines():
        digest, rel = line.split(None, 1)
        p = ROOT / rel.strip()
        state = "missing" if not p.exists() else ("OK" if sha(p) == digest else "DIFFERS")
        bad += state != "OK"
        print(f"{state:8s} {rel.strip()}")
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--verify-only", action="store_true")
    a = ap.parse_args()
    if not a.verify_only:
        fams = a.only or list(FILES)
        for fam in fams:
            for rel, url in FILES.get(fam, []):
                print("download", rel); get(url, RAW / rel)
            for rel, url, name in ZIP_MEMBERS.get(fam, []):
                print("zip member", rel); member(url, name, RAW / rel)
        for pdf, txt in PDFTEXT.items():
            if (RAW / pdf).exists():
                subprocess.run(["pdftotext", "-layout", str(RAW / pdf), str(RAW / txt)], check=True)
        pq = RAW / "3w/WELL-00001_20170201010207.parquet"
        if pq.exists():
            import pandas as pd                                    # needs pyarrow
            pd.read_parquet(pq).reset_index().to_csv(pq.with_suffix(".csv"), index=False)
    sys.exit(1 if verify() else 0)


if __name__ == "__main__":
    main()
