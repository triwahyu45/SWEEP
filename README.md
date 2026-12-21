# SWEEP

![SWEEP preview](social-preview.jpg)

Windows PC performance forensics, deep storage X-ray, safe tiered cache/bloat cleanup, full-SHA-256 deduplication, and File Explorer Quick Access repair.

## What It Includes
- [`SKILL.md`](SKILL.md) — Safety contract, 4-tier cleanup workflow, and verified Windows pitfalls.
- [`scripts/sweep_audit.py`](scripts/sweep_audit.py) — Zero-dependency, 100% read-only Python forensics (`--mode perf|disk|dups|all`) with `os.scandir` speed, Win32 `GetCompressedFileSizeW` sparse-file checks, local AI model inventory, and full SHA-256 duplicate verification.
- [`scripts/sweep_quick_access.ps1`](scripts/sweep_quick_access.ps1) — Windows File Explorer Quick Access inspector (`[PINNED]` vs `[FREQ]`) and multi-round safe bulk unpinner.

## Quick Start
```powershell
python -B scripts/sweep_audit.py --mode perf
python -B scripts/sweep_audit.py --mode disk --drives C D
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/sweep_quick_access.ps1 -Action list
```

## Optional support

ARSENAL skills are free and open source under the MIT License. If you'd like to support maintenance, use [Trakteer](https://trakteer.id/triwahyu45) or [Saweria](https://saweria.co/triwahyu45).
