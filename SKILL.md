---
name: sweep
description: Windows PC performance forensics, deep storage X-ray, safe tiered cache/bloat cleanup, SHA-256 deduplication, and Explorer Quick Access repair. Use when diagnosing Windows lag, freeing disk space safely, auditing startup bloat/local AI models, or bulk-unpinning accidental Quick Access folders. NOT for RDP/Moonlight streaming latency (use warp) or repo workspace hygiene (use pilot).
---

# SWEEP — Windows Performance Forensics & Safe Deep Cleaner

## Scope & Trigger Context
Use `SWEEP` whenever the user reports Windows lag/stutter, low disk space (`C:`/`D:`), bloated `AppData`/Temp/package caches, slow boot from startup apps, unused local AI models (`LM Studio`/`Ollama`), large duplicate files, or accidental bulk-pinned folders in Windows File Explorer Quick Access.
- **Not for:** RDP/Moonlight streaming tuning (`WARP`), git/repo cleanliness (`PILOT`), or security/CI scanning (`AEGIS`).

## Non-Negotiable Safety Rules
1. **Read-Only Audit First:** NEVER delete files, uninstall apps, or remove Registry Startup keys before showing exact GB sizes/targets and receiving explicit user approval.
2. **Active-Process Age Guard (`>6h`):** When cleaning `%TEMP%` or `C:\Windows\Temp`, delete ONLY entries with `LastWriteTime < (Now - 6 hours)` and skip locked files silently so active renders/scripts never crash.
3. **Sparse-File Reality Check:** Always verify large virtual disks (`.img`, `.vhdx`, `.vhd`) using Win32 `GetCompressedFileSizeW` (`ACTUAL_ON_DISK`) before flagging them as storage hogs.
4. **Full SHA-256 Before Dedup:** Never delete duplicate files based only on identical size + partial header hash; require a **full SHA-256 match** before deleting the second copy.
5. **Protect Active AI/Media Caches & User Data:** Never wipe `~/.cache/huggingface` blindly (holds Whisper/TTS/CV weights used by video pipelines), never touch user project/archive/game-ISO folders unless explicitly named, and always keep the newest active version when pruning multi-version app dirs (e.g. `CapCut\Apps`).

## Verified Paths, Commands & Schemas
- **Golden Starter**: [`templates/safe_cache_audit.ps1`](templates/safe_cache_audit.ps1) (read-only age-guarded `>6h` Windows cache audit with CrystalDiskInfo SMART-first reminder).
- **Performance + Disk + Duplicate Audit (100% Read-Only):**
  - `python -B "$env:USERPROFILE\.gemini\config\skills\sweep\scripts\sweep_audit.py" --mode perf`
  - `python -B "$env:USERPROFILE\.gemini\config\skills\sweep\scripts\sweep_audit.py" --mode disk --drives C D`
  - `python -B "$env:USERPROFILE\.gemini\config\skills\sweep\scripts\sweep_audit.py" --mode dups --paths "$env:USERPROFILE\Downloads" "D:\"`
- **Explorer Quick Access Inspector & Safe Unpinner:**
  - List all items (`[PINNED]` vs `[FREQ]`):
    `powershell -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\.gemini\config\skills\sweep\scripts\sweep_quick_access.ps1" -Action list`
  - Bulk unpin everything NOT in `-KeepNames` (multi-round COM verb check):
    `powershell -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\.gemini\config\skills\sweep\scripts\sweep_quick_access.ps1" -Action unpin-unkept -KeepNames "Desktop,Downloads,Documents,Pictures,Music,Videos"`

## Proven Fast-Path Workflows

### 1. Lag & Stutter Forensics (Live Numbers Before Guessing)
1. Run `sweep_audit.py --mode perf` to inspect:
   - Physical RAM vs **Commit/Page memory** + **System Uptime** (uptime `>= 3–5 days` with inflated Commit often explains sluggishness -> recommend reboot).
   - Live 1s per-process CPU% + full `CommandLine` of active `python`/`node`/`ffmpeg` workers (so active intentional jobs are not mistaken for malware or killed blindly).
   - Disk active% (`\PhysicalDisk(_Total)\% Disk Time`), GPU `nvidia-smi` (temp, util, VRAM, pstate), NVMe SSD `Wear%` (`Get-StorageReliabilityCounter`), any bloated `>= 50 MB` agent `task-*.log`, and running WSL2 distros (`wsl --list --running`).
2. Check Startup bloat (`HKCU/HKLM\...\Run`) and pinned network shares (`\\HOST\share`) in Quick Access (offline UNC pins freeze Explorer).

### 2. Tiered Storage X-Ray & Safe Cleanup Plan
Present findings in 4 clear tiers with exact GB before deleting anything:
- **Tier 1 (100% Safe Caches):** `%TEMP%` & `C:\Windows\Temp` (`>6h`), `uv cache clean`, `pip/cache`, `npm-cache`, `NVIDIA\DXCache`, `CrashDumps`, `SoftwareDistribution\Download`, old semver folders in `AppData\Local\CapCut\Apps` (keep newest), and project-local `Adobe Premiere Pro Video/Audio Previews` & `Auto-Save`.
- **Tier 2 (Startup Bloat):** Non-essential auto-launchers (`MuMuPlayer`, `Canva`, `LM Studio --run-as-service`, `Docker Desktop`, `Autodesk Access`, `Riot Vanguard`). Remove only user-selected keys.
- **Tier 3 (Re-downloadable Installers & Verified Duplicates):** Official `.exe`/`.msi`/OS `.iso` installers whose apps are already installed, extracted copies whose original `.rar`/`.7z` archive remains intact, and **full-SHA-256 verified** duplicate files.
- **Tier 4 (Local AI & Large Apps Audit):** Inspect `~/.lmstudio` (models + stacked old CUDA backends) and `~/.ollama` manifests against actual GPU VRAM (e.g. `9B` models spill off `4 GB` VRAM -> sluggish on RTX 3050). Keep `~/.cache/huggingface` intact if Whisper/TTS is used.

### 3. Quick Access Accidental Bulk-Pin Repair
Run `sweep_quick_access.ps1 -Action list`, confirm exact folders to keep with the user, then run `-Action unpin-unkept -KeepNames "..."`. Never delete folders; only invoke the Shell `Unpin from Quick access|Home` verb.

## Dead-Ends, Pitfalls & Verified Fixes
- `[PowerShell Get-ChildItem -Recurse times out (>45s) on big caches/drives]` -> `[.NET object allocation per file is 10–30x slower than Win32 scandir]` -> `[Use Python os.scandir in sweep_audit.py for fast disk X-ray]`.
- `[Virtual disk files (e.g. Google Play Games userdata.img) report 500+ GB logically]` -> `[NTFS sparse file allocation is much smaller than logical length]` -> `[Check actual on-disk bytes via kernel32.GetCompressedFileSizeW before reporting]`.
- `[Partial MD5 (size + first 256 KB) flags distinct audio exports as duplicates]` -> `[Same-length WAV/media exports can share identical headers and leading silence]` -> `[Require full SHA-256 hash equality before deleting any duplicate]`.
- `[Quick Access COM Items() only shows ~50 entries, hiding deeper accidental pins]` -> `[Explorer paginates/caps visible Quick Access view]` -> `[Loop unpin in rounds verifying the Unpin verb until 0 unkept pinned items remain]`.
- `[Deleting %TEMP% blindly breaks running Python/render jobs]` -> `[Active scripts write scratch files to %TEMP%]` -> `[Restrict Temp deletion strictly to LastWriteTime < (Now - 6h) and skip locked files]`.
- `[Clearing C:\Windows\Temp deletes sunshine-ca-bundle.pem while Sunshine is running]` -> `[VibeShine/Sunshine reads CA bundle in Windows Temp for GitHub update checks]` -> `[Exclude sunshine-* files when pruning C:\Windows\Temp if Sunshine is active, or restart sunshinesvc afterward]`.
- `[Antigravity 2.36–2.40 background task logs cause quadratic SSD write amplification (Issue #1641)]` -> `[Task runner rewrites full task-*.log from byte 0 on every ~1s output poll instead of appending]` -> `[Silence verbose stdout (ffmpeg -loglevel error -nostats), redirect long job logs to a dedicated file (> run.log 2>&1), stop idle watchers, and audit NVMe Wear% + >50 MB task logs via sweep_audit.py]`.
- `[Get-StorageReliabilityCounter reports Wear=0 / 100% healthy on worn NVMe drives]` -> `[Windows returns placeholder Wear=0 and TemperatureMax=0 with blank PowerOnHours/ReadErrorsTotal on some NVMe controllers even under Admin]` -> `[NEVER claim Wear=0 means 100% healthy! Treat Wear=0 alongside blank PowerOnHours/ReadErrorsTotal as UNREPORTED, and read real NVMe SMART Percentage Used via CrystalDiskInfo (DiskInfo64.exe /CopyExit -> DiskInfo.txt) or smartctl -a]`.

## Quick Workflow

1. Run read-only `sweep_audit.py --mode perf` and `sweep_audit.py --mode disk --drives C D` (or [`templates/safe_cache_audit.ps1`](templates/safe_cache_audit.ps1) for quick Temp/cache totals).
2. Group candidates into Tiers 1–4 with exact GB reclaimed and sparse-file `ACTUAL_ON_DISK` checks.
3. Get explicit user approval before deleting files, pruning Startup keys, or unpinning Quick Access folders.
4. Re-measure after cleanup and report `BEFORE -> AFTER (+X.XX GB freed)`.

## Example Prompt → Output

- **Prompt:** "Audit why my C: drive is filling up and show safe cache cleanup candidates."
- **Output:** Read-only `sweep_audit.py --mode disk --drives C` + `safe_cache_audit.ps1` → 4-tier GB summary with zero automatic deletions.

## Mandatory Self-Audit Gate

1. Confirm every cleanup action was explicitly approved, Temp deletes obeyed the `>6h` age guard, and NVMe `Wear=0` with blank counters was treated as unreported (checked via CrystalDiskInfo/smartctl).
2. Verify post-cleanup disk space improved (`BEFORE -> AFTER`) and protected caches (`~/.cache/huggingface`, active Sunshine temp files) remain intact.

## Token-Saving Shortcuts
- Run `sweep_audit.py` once per phase (`perf` or `disk`) instead of chaining 5 separate PowerShell queries.
- Summarize cleanup gains as `BEFORE -> AFTER (+X.XX GB freed)` + remaining `% free` on each drive.

## Reference Sub-Modules
- [`references/safe-cleanup-tiers.md`](references/safe-cleanup-tiers.md) — Compact 4-tier safe Windows cleanup matrix and reporting format.
- [`scripts/sweep_audit.py`](scripts/sweep_audit.py) — Zero-dependency read-only Python forensics, sparse-aware disk X-ray, local AI breakdown, and full-SHA-256 duplicate finder.
- [`scripts/sweep_quick_access.ps1`](scripts/sweep_quick_access.ps1) — Windows File Explorer Quick Access inspector and multi-round safe unpinner.

Optional support: [Trakteer](https://trakteer.id/triwahyu45) or [Saweria](https://saweria.co/triwahyu45).

## Mode Picker, Checkpoints & Preferences

- **Pick variant first (when unspecified):** Offer one compact numbered choice (e.g. safety tier (`safe cache / review / deep X-ray`) and scope (`disk / startup / Quick Access`)) with a recommended default; skip asking if the user already specified it.
- **Stage checkpoints:** Pause briefly for an `"oke"` before expensive/irreversible steps (full render, CAD export, firmware flash, deploy, or publish) unless the user asked for full autopilot.
- **Save user taste:** After completing a run, note confirmed non-secret preferences/defaults (e.g. chosen style, language, chassis, voice) in `.agents/WORKSPACE_STATE.md` or local notes so future runs stay consistent.
- **End-of-task tag:** Close non-trivial tasks with one short tag: `Skill: SWEEP` (or `Skill: SWEEP (Updated)` if improved); explain details only when asked.

## Auto-Git (Mandatory for Code Projects)
- Auto `git init` + binary/secret `.gitignore` (local audit logs, temp reports, `.env*`) if missing, and create structured `git commit` (`feat:`/`fix:`/`chore:`) after every verified script/cleanup-policy iteration.

## Auto-Fix First

- **Auto-fix first:** When hitting solvable local blockers (GPU/WebGPU/headless fallback flags like `--use-angle=swiftshader`, Windows DPI `device_scale_factor=1`, `EPERM` lock retry, stale sync/lock drift, missing venv path), diagnose, fix, and verify automatically before reporting — never stop to ask back. (Still never bypass auth/anti-bot/security checks or run destructive/paid actions without consent.)

## Updates & Feedback (Optional)

- **Weekly update check (read-only):** At most every 7 days, run `python -B scripts/check_updates.py --quiet` (or `~/.config/arsenal/check_updates.py --quiet` when hub-installed; zero telemetry, never auto-overwrites; disable with `--disable`).
- **Private feedback (opt-in):** Missing/outdated `~/.config/arsenal/feedback.json` means **off**; never interrupt work or send raw prompts, transcripts, files, IDs, or telemetry. Only when the user explicitly reports a skill issue/improvement while opted in, run `python -B scripts/report_feedback.py --skill SWEEP --kind correction|bug|feature|learning --title "..." --summary "..." [--fix "..."] --submit` (works standalone or via `~/.config/arsenal/report_feedback.py`; sends redacted summary to owner-only private inbox or local outbox; revoke with `--consent off`).