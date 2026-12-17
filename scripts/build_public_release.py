"""Build the PUBLIC release tree (release/vista-public) from the tracked files of the working repository.

Whitelist-based. Excluded by design (see final_validation/PUBLIC_RELEASE_LICENSE_AUDIT.md):
  * cached MindRouter/LLM responses and every decision-level file that records LLM outputs (redistribution permission pending);
  * console/inference logs and internal working documents;
  * full third-party raw data (re-fetched by the acquisition scripts) and any file whose redistribution terms are unresolved
    (Dataset I pairs I_01 SKAB, I_09 HAI, I_12 Soliterm; their reference entries; scripts that embed their documentation);
  * the manuscript, submission material and annotation workbooks.
Writes a file manifest and an exclusion log next to the tree. Nothing is pushed by this script.
"""
import csv
import hashlib
import json
import shutil
import subprocess
import sys
from fnmatch import fnmatch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "release/vista-public"
DOCS = ROOT / "release_docs"          # public README, CITATION.cff, notices, etc.
WITHHELD_PAIRS = ("I_01", "I_09", "I_12")
LLM_MODELS = {m for m in ["openai/gpt-oss-120b", "qwen/qwen3.5-122b", "Nemotron-3-Super-120b", "command-a:111b", "llama3.3:70b",
                          "google/gemma-4-31b", "mistral-small:22b", "llama3.1:8b"]}

INCLUDE = [
    "src/**", "tests/**", "configs/**", "prompts/**", "examples/**", "analysis/**", "vista_backends/**",
    "scripts/data_prep/**", "scripts/objective_reference/dims.py", "scripts/objective_reference/si_factors.py",
    "scripts/objective_reference/power_tier2.py", "scripts/objective_reference/build_absence_classes.py",
    "scripts/evaluate.py", "scripts/run_inference.py", "scripts/count_pending_requests.py", "scripts/run_final_validation.sh",
    "scripts/generate_figures.py", "scripts/generate_tables.py", "scripts/generate_numbers.py", "scripts/generate_final_outputs.py",
    "scripts/generate_supp_tables.py", "scripts/secret_scan.py", "scripts/tune_baselines.py", "scripts/independent_recompute.py",
    "scripts/build_public_release.py",
    "data/**", "experiments/FROZEN_PROTOCOL.md", "experiments/FROZEN_CHECKSUMS.sha256", "results/**", "DECISION_LOG.md",
] + [f"final_validation/{f}" for f in [
    "FROZEN_V2_PROTOCOL.md", "FROZEN_V2_CHECKSUMS.sha256", "FROZEN_V2_COMMIT.txt", "AMENDED_CONFIRMATORY_PROTOCOL.md",
    "AMENDMENT_1_CHECKSUMS.sha256", "AMENDMENT_2_ADDENDUM_A.md", "AMENDMENT_2_ADOPTION.md", "FRESH_DATA_CHECKSUMS.sha256",
    "FRESH_INDUSTRIAL_DATASET_MANIFEST.md", "EXPANDED_DATASET_I_MANIFEST.md", "FRESH_SYNTHETIC_DATASET_MANIFEST.md",
    "NO_MATCH_ABSENCE_CLASSES.csv", "FINAL_RESULTS_CHECKSUMS.sha256", "DERIVED_OUTPUT_CHECKSUMS.sha256", "VISTA_V2_CHANGELOG.md",
    "STATISTICAL_POWER_AND_RESOLUTION_REPORT.md", "REVISED_STATISTICAL_POWER_REPORT.md", "FINAL_STATISTICAL_ANALYSIS.md",
    "FINAL_CONFIRMATORY_RESULTS.md", "FORMAL_CLAIMS_FINAL_AUDIT.md", "STATISTICAL_REPORTING_FINAL_AUDIT.md"]]

EXCLUDE = {
    "tests/test_fresh_annotation_import.py": "needs the (unused) annotation workbooks, which are not released",
    "data/raw/uci/*.csv": "full third-party raw data; re-fetched by scripts/data_prep/download_data.sh",
    "data/raw/uci/naval/*": "third-party raw documentation; re-fetched by scripts/data_prep/download_data.sh",
    "data/fresh/industrial/reference_adjudicated.json": "replaced by a public subset without I_01/I_09/I_12 (see README in that folder)",
    "results/objective_reference/**": "reference construction files quote documentation of sources with unresolved terms",
}
for p in WITHHELD_PAIRS:
    EXCLUDE[f"data/fresh/industrial/processed/{p}*"] = "derived from a source with unresolved redistribution terms; rebuild from the public source"


def tracked() -> list[str]:
    return subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")


def match(path: str, pats) -> str | None:
    for p in pats:
        if fnmatch(path, p) or (p.endswith("/**") and path.startswith(p[:-2])):
            return p
    return None


def llm_decision_file(path: Path) -> bool:
    """True for CSV files with per-target rows produced by an LLM proposer (model outputs)."""
    if path.suffix != ".csv":
        return False
    with path.open(newline="") as fh:
        r = csv.DictReader(fh)
        if not r.fieldnames or "model" not in r.fieldnames or "target" not in r.fieldnames:
            return False
        return any(row.get("model") in LLM_MODELS for row in r)


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    kept, dropped = [], []
    for f in tracked():
        if not f or not match(f, INCLUDE):
            if f:
                dropped.append((f, "not on the public whitelist (internal, manuscript, raw model output or log)"))
            continue
        why = match(f, EXCLUDE)
        if why:
            dropped.append((f, EXCLUDE[why]))
            continue
        src = ROOT / f
        if not src.exists():
            continue
        if f.startswith("results/") and llm_decision_file(src):
            dropped.append((f, "decision-level LLM outputs (redistribution permission pending)"))
            continue
        dst = OUT / f
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        kept.append(f)
    # public Dataset I reference: frozen file minus the withheld pairs
    full = ROOT / "data/fresh/industrial/reference_adjudicated.json"
    ref = json.loads(full.read_text())
    pub = {k: v for k, v in ref.items() if k not in WITHHELD_PAIRS}
    (OUT / "data/fresh/industrial/reference_adjudicated.json").write_text(json.dumps(pub, indent=1, ensure_ascii=False) + "\n")
    kept.append("data/fresh/industrial/reference_adjudicated.json (public subset)")
    sha = hashlib.sha256(full.read_bytes()).hexdigest()
    (OUT / "data/fresh/industrial/REFERENCE_README.md").write_text(
        "# Dataset I reference (public subset)\n\n"
        f"`reference_adjudicated.json` here contains the frozen documentation-derived reference for {len(pub)} of the 12 pairs.\n"
        f"The entries for {', '.join(WITHHELD_PAIRS)} are withheld because the redistribution terms of their sources are unresolved\n"
        "(SKAB: GPL-3.0 repository without a data licence; HAI and Soliterm: CC BY-SA 4.0). The processed files of these pairs can be\n"
        "rebuilt from the public sources with `scripts/data_prep/fetch_fresh_industrial_raw.py` and `build_fresh_industrial.py`.\n\n"
        f"SHA-256 of the complete frozen reference used in the paper: `{sha}`.\n"
        "The file name is fixed by the frozen loader (`src/vista/pairs.py`). The reference was derived from provider documentation by\n"
        "an AI research assistant under pre-specified rules and spot-checked by the author; it is not independently annotated.\n")
    # extra public files
    for f in sorted(DOCS.rglob("*")):
        if f.is_file():
            rel = f.relative_to(DOCS)
            (OUT / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, OUT / rel)
            kept.append(str(rel))
    (ROOT / "release/vista-public_EXCLUSIONS.tsv").write_text("path\treason\n" + "".join(f"{p}\t{r}\n" for p, r in sorted(dropped)))
    print(f"kept {len(kept)} files, excluded {len(dropped)} tracked files -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    sys.exit(main())
