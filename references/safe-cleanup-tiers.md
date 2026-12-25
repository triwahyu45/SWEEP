# Safe Cleanup Tiers (`SWEEP`)

Always run read-only discovery **first**, show exact sizes (`GB`) and targets, and wait for explicit approval before deleting anything.

## Discovery Commands (Read-Only)

```powershell
python -B scripts/sweep_audit.py --mode perf
python -B scripts/sweep_audit.py --mode disk --drives C D
python -B scripts/sweep_audit.py --mode dups --paths "$env:USERPROFILE\Downloads" --min-dup-mb 100
```

## 4-Tier Cleanup Matrix

| Tier | Safety | Typical Targets | Guardrails |
| :--- | :--- | :--- | :--- |
| **Tier 1** | Safe caches | `%TEMP%`, `C:\Windows\Temp`, `uv`/`pip`/`npm` caches, `NVIDIA\DXCache`, `CrashDumps`, `SoftwareDistribution\Download`, old app version dirs | Delete Temp items **only if `LastWriteTime < Now - 6h`**; skip locked files; exclude `sunshine-*` while Sunshine runs; keep newest app version |
| **Tier 2** | Startup bloat | Non-essential `HKCU/HKLM\...\Run` entries (updaters, idle launchers, tray helpers) | Disable/remove only user-selected keys; export key backup before changes |
| **Tier 3** | Installers & dups | Already-installed `.exe`/`.msi`/`.iso` installers, extracted archives with intact originals, large duplicate files | Require **full SHA-256 hash equality** before deleting any duplicate copy (never size or partial MD5 alone) |
| **Tier 4** | Local AI & big apps | Unused local LLM models and stacked CUDA backends (`LM Studio`, `Ollama`), large game/VM images | Check sparse `.img`/`.vhdx` via `GetCompressedFileSizeW` first; protect `~/.cache/huggingface` when Whisper/TTS/CV pipelines rely on it |

## Reporting Format

Summarize results compactly as:

- `BEFORE -> AFTER (+X.XX GB freed)`
- Remaining free space (`GB` / `%`) per audited drive
- Skipped active/protected items (1 line)
