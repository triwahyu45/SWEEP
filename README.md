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

## Optional Support (Global & Indonesia)

All ARSENAL skills are **100% free & open source (MIT License)**. If this skill saved you time or helped your project, any optional tip genuinely helps keep it maintained and free for everyone!

| Platform | Best For | Payment Methods |
| :--- | :--- | :--- |
| **Direct QRIS** | **Indonesia · 0% Fee (Scan below)** | All m-Banking & E-Wallets (GoPay · DANA · OVO · ShopeePay) |
| [**SociaBuzz TRIBE**](https://sociabuzz.com/triwahyu45/tribe) | **Global / International** | PayPal · Visa · Mastercard · Amex · UnionPay · Apple Pay · Google Pay |
| [**Trakteer**](https://trakteer.id/triwahyu45) | **Indonesia** | QRIS · GoPay · DANA · OVO · Bank Transfer |
| [**Saweria**](https://saweria.co/triwahyu45) | **Indonesia** | QRIS · GoPay · DANA · OVO · ShopeePay · Virtual Account |

<p align="center">
  <img src="https://raw.githubusercontent.com/triwahyu45/ARSENAL/main/docs/assets/qris-detronics.png" width="220" alt="Direct QRIS DETRONICS ID - ELECTRONICS NMID ID1026581652942" /><br />
  <sub><b>DETRONICS ID - ELECTRONICS</b> · NMID: <code>ID1026581652942</code> · <a href="https://raw.githubusercontent.com/triwahyu45/ARSENAL/main/docs/assets/qris-detronics.png">Download QRIS</a></sub>
</p>

More skills, live demos & audio: [**ARSENAL Launcher**](https://triwahyu45.github.io/ARSENAL/#support-hub) · [**GitHub Hub**](https://github.com/triwahyu45/ARSENAL)
