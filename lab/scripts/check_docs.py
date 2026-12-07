"""CI check for the plan and docs: required files exist and relative links point to real files."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REQUIRED = ["README.md", "docs/PLAN.md", "docs/research/clinical-evidence.md", "docs/design/ux-spec.md", "lab/README.md"]
bad = [f"missing: {p}" for p in REQUIRED if not (ROOT / p).exists()]
for md in list(ROOT.glob("*.md")) + list((ROOT / "docs").rglob("*.md")) + list((ROOT / "lab").glob("*.md")):
    for target in re.findall(r"\]\(([^)#\s]+)", md.read_text(encoding="utf-8")):
        if re.match(r"^[a-z]+:", target):
            continue
        if not (md.parent / target).exists():
            bad.append(f"{md.relative_to(ROOT)}: broken link -> {target}")
print("\n".join(bad) or "docs OK")
sys.exit(1 if bad else 0)
