"""python -m vista_backends {check,infer,evaluate}

  check     list the models the server offers and whether the configured ones are available (no generation)
  infer     request mapping proposals (and self-verification) for schema pairs; responses are cached
  evaluate  run scripts/evaluate.py on the cached responses of a backend (offline)
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))


def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cmd_check(a) -> int:
    from vista_backends.client import BackendClient, load_backend
    b = load_backend(a.backend, a.base_url)
    print(f"backend: {b.name}  url: {b.base_url}")
    try:
        have = set(BackendClient(b).list_models())
    except Exception as e:  # noqa: BLE001
        print(f"cannot reach the server: {str(e)[:200]}")
        if b.name == "ollama":
            print("start it with `ollama serve` (or open the Ollama app), then re-run this check")
        return 1
    ok = True
    for study, sent in b.models.items():
        present = sent in have or (b.name == "ollama" and f"{sent}:latest" in have)
        mark = "available" if present else "missing" + (f"  ->  ollama pull {sent}" if b.name == "ollama" else "")
        print(f"  {study:22} as {sent:22} {mark}")
        ok &= present or study != b.default_model
    print("default model available" if ok else f"default model {b.default_model} is missing")
    return 0 if ok else 1


def cmd_infer(a) -> int:
    from vista.pairs import load_pairs
    from vista_backends.client import BackendClient, load_backend, study_params
    b = load_backend(a.backend, a.base_url, a.cache_dir)
    models = a.models.split(",") if a.models else [b.default_model]
    for m in models:
        b.backend_model(m); study_params(m)          # fail early on unknown models
    run_one = _script("run_inference").run_one         # the study's request sequence (map, then verify)
    client = BackendClient(b, timeout=a.timeout)
    pairs = load_pairs(a.pairs)
    if not pairs:
        raise SystemExit(f"no pairs match {a.pairs!r}")
    log = ROOT / f"experiments/logs/{a.run}_manifest.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    jobs = [(m, p, r) for m in models for p in pairs for r in range(a.repeats)]
    print(f"{b.name} at {b.base_url}: {len(jobs)} jobs ({len(models)} models x {len(pairs)} pairs x {a.repeats} repeats)")
    print(f"responses cached in {b.cache_dir}", flush=True)
    t0, done, bad = time.time(), 0, 0
    with ThreadPoolExecutor(a.workers) as ex, open(log, "a") as fh:
        futs = {ex.submit(run_one, client, m, study_params(m), p, r): (m, p["pair_id"], r) for m, p, r in jobs}
        for f in as_completed(futs):
            m, pid, r = futs[f]
            try:
                rows = f.result()
            except Exception as e:  # noqa: BLE001 - record and continue
                rows = [{"pair_id": pid, "model": m, "stage": "map", "repeat": r, "status": "exception", "error": str(e)[:300]}]
            for row in rows:
                row["backend"] = b.name
                fh.write(json.dumps(row) + "\n")
                if row.get("status") != "ok":
                    bad += 1
                    print(f"  {pid} {m} {row.get('stage')}: {row.get('status')} {row.get('error') or ''}", flush=True)
            done += 1
            print(f"  {done}/{len(jobs)} done, {time.time() - t0:.0f}s", flush=True)
    print(f"finished; {bad} request(s) not ok; manifest: {log.relative_to(ROOT)}")
    return 0 if bad == 0 else 2


def cmd_evaluate(a, rest: list[str]) -> int:
    from vista_backends.client import load_backend
    b = load_backend(a.backend, None, a.cache_dir)
    ev = _script("evaluate")
    ev.CACHE = Path(b.cache_dir)                       # read this backend's responses
    if "--models" not in rest:
        rest += ["--models", b.default_model]
    if b.name != "mindrouter" and "--no-embedding" not in rest:
        rest += ["--no-embedding"]                     # the embedding baseline uses MindRouter's embedding model
    sys.argv = ["evaluate.py"] + rest
    ev.main()
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(prog="python -m vista_backends", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("check", "infer", "evaluate"):
        p = sub.add_parser(name)
        p.add_argument("--backend", default=None, help="ollama (default) or mindrouter; or set VISTA_BACKEND")
        if name != "evaluate":
            p.add_argument("--base-url", default=None, help="override the endpoint, e.g. http://gpu-host:11434/v1")
        if name != "check":
            p.add_argument("--cache-dir", default=None, help="response cache (default: the backend's cache_dir)")
    p = sub.choices["infer"]
    p.add_argument("--pairs", required=True, help="pair selector, e.g. B_ai4i, S:fresh, I:fresh")
    p.add_argument("--models", default=None, help="study model ids, comma-separated (default: the backend's default)")
    p.add_argument("--run", default="local", help="name of the manifest in experiments/logs/")
    p.add_argument("--repeats", type=int, default=1)
    p.add_argument("--workers", type=int, default=1, help="parallel requests (Ollama serves one at a time by default)")
    p.add_argument("--timeout", type=int, default=600, help="seconds per request")
    if len(sys.argv) > 1 and sys.argv[1] == "evaluate":
        a, rest = ap.parse_known_args()
        if "--v2" in rest and os.environ.get("VISTA_VERSION") != "2":
            # VISTA v2's unit parser is selected process-wide before vista is imported
            import subprocess
            return subprocess.call([sys.executable, str(Path(__file__).resolve())] + sys.argv[1:],
                                   env=dict(os.environ, VISTA_VERSION="2"))
        return cmd_evaluate(a, rest)
    a = ap.parse_args()
    return {"check": cmd_check, "infer": cmd_infer}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
