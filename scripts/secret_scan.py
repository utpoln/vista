"""Scan a directory tree for credentials, personal absolute paths and e-mail addresses before any release.
Exit code 1 if findings. Usage: python scripts/secret_scan.py <dir>"""
import re, sys, os
from pathlib import Path
root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
PATTERNS = {
    "api_key_like": re.compile(r"(?i)(api[_-]?key|secret|token|password|bearer)\s*[:=]\s*['\"]?[A-Za-z0-9_\-\.]{16,}"),
    "sk_key": re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}"),
    "aws_key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "private_key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "home_path": re.compile(r"/(Users|home)/[A-Za-z0-9_.-]+/"),
    "email": re.compile(r"[A-Za-z0-9._%+-]+@(?!anthropic\.com)[A-Za-z0-9.-]+\.(?:com|edu|org|net|io)\b"),
}
ALLOW_EMAIL = {"noreply@anthropic.com", "naha7197@vandals.uidaho.edu"}  # author contact, public by the author's decision
SKIP_DIRS = {".git", ".venv", "__pycache__", "node_modules"}
findings = []
for dp, dns, fns in os.walk(root):
    dns[:] = [d for d in dns if d not in SKIP_DIRS]
    for fn in fns:
        p = Path(dp) / fn
        if p.suffix.lower() in {".png", ".pdf", ".zip", ".gz", ".pyc", ".jpg"} or p.stat().st_size > 50_000_000:
            continue
        try:
            text = p.read_text(errors="ignore")
        except Exception:
            continue
        for name, rx in PATTERNS.items():
            for m in rx.finditer(text):
                s = m.group(0)
                if name == "email" and (s in ALLOW_EMAIL or s.endswith("example.com")):
                    continue
                findings.append((str(p.relative_to(root)), name, s[:60]))
for f in findings[:200]:
    print(*f, sep=" | ")
print(f"{len(findings)} findings in {root}")
sys.exit(1 if findings else 0)
