#!/usr/bin/env python3
"""SWEEP read-only Windows performance, storage, cache, and SHA-256 duplicate auditor."""
import argparse
import collections
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
import subprocess
import sys


def run_ps(cmd: str) -> str:
    res = subprocess.run(
        ["powershell", "-NoProfile", "-Command", cmd],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return (res.stdout or "").strip()


def physical_file_size(path: str) -> int:
    try:
        if os.name == "nt":
            high = wintypes.DWORD(0)
            low = ctypes.windll.kernel32.GetCompressedFileSizeW(path, ctypes.byref(high))
            if low != 0xFFFFFFFF:
                return (high.value << 32) + low
        return os.path.getsize(path)
    except OSError:
        return 0


def dir_size_fast(path: str, max_files: int = 250000, physical: bool = False):
    total = 0
    cnt = 0
    stack = [path]
    while stack:
        cur = stack.pop()
        try:
            with os.scandir(cur) as it:
                for e in it:
                    try:
                        if e.is_symlink():
                            continue
                        if e.is_file(follow_symlinks=False):
                            sz = physical_file_size(e.path) if physical else e.stat(follow_symlinks=False).st_size
                            total += sz
                            cnt += 1
                            if cnt >= max_files:
                                return total, True
                        elif e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                    except OSError:
                        pass
        except OSError:
            pass
    return total, False


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def audit_perf():
    ps = r"""
$os = Get-CimInstance Win32_OperatingSystem
$tot = [math]::Round($os.TotalVisibleMemorySize/1MB,2)
$free = [math]::Round($os.FreePhysicalMemory/1MB,2)
$used = [math]::Round($tot-$free,2)
$vtot = [math]::Round($os.TotalVirtualMemorySize/1MB,2)
$vused = [math]::Round(($os.TotalVirtualMemorySize-$os.FreeVirtualMemory)/1MB,2)
$up = (Get-Date) - $os.LastBootUpTime
Write-Output ("UPTIME: {0}d {1}h {2}m | RAM: {3}/{4} GB ({5}%) | Commit: {6}/{7} GB" -f $up.Days,$up.Hours,$up.Minutes,$used,$tot,[math]::Round($used/$tot*100,1),$vused,$vtot)

$hb = (Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power' -Name HiberbootEnabled -ErrorAction SilentlyContinue).HiberbootEnabled
$hibSz = if (Test-Path 'C:\hiberfil.sys') { [math]::Round((Get-Item 'C:\hiberfil.sys' -Force).Length/1GB,2) } else { 0 }
Write-Output ("FAST STARTUP: HiberbootEnabled={0} | hiberfil.sys={1} GB" -f $(if($null -eq $hb){"UNREPORTED"}else{$hb}), $hibSz)

$cores = (Get-CimInstance Win32_ComputerSystem).NumberOfLogicalProcessors
$c = Get-Counter '\Process(*)\% Processor Time','\PhysicalDisk(_Total)\% Disk Time' -ErrorAction SilentlyContinue
$c.CounterSamples | Where-Object { $_.Path -like '*% disk time*' } | ForEach-Object { Write-Output ("Disk Active: {0:N1}%" -f $_.CookedValue) }
Write-Output "--- LIVE TOP CPU % ---"
$c.CounterSamples | Where-Object { $_.Path -like '*% processor time*' -and $_.InstanceName -notin @('_total','idle') -and $_.CookedValue -gt 1 } |
  Sort-Object CookedValue -Descending | Select-Object -First 8 |
  ForEach-Object { "  {0,-24} {1,5:N1}% total CPU" -f $_.InstanceName, ($_.CookedValue/$cores) }

Write-Output "--- TOP 8 RAM (grouped) ---"
Get-Process | Group-Object ProcessName | ForEach-Object {
  [pscustomobject]@{ Name=$_.Name; Cnt=$_.Count; MB=[math]::Round(($_.Group|Measure-Object WorkingSet64 -Sum).Sum/1MB,0) }
} | Sort-Object MB -Descending | Select-Object -First 8 | Format-Table -AutoSize | Out-String

Write-Output "--- ACTIVE PYTHON/NODE COMMANDS ---"
Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe' OR Name='node.exe'" |
  Select-Object -First 10 | ForEach-Object { "  PID=$($_.ProcessId) | $($_.Name) | $($_.CommandLine)" }

Write-Output "--- STARTUP (HKCU+HKLM Run) ---"
Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run','HKLM:\Software\Microsoft\Windows\CurrentVersion\Run' -ErrorAction SilentlyContinue |
  ForEach-Object { $_.PSObject.Properties | Where-Object { $_.Name -notlike 'PS*' } | ForEach-Object { "  $($_.Name) = $($_.Value)" } }

if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
  Write-Output "--- GPU ---"
  nvidia-smi --query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total,pstate --format=csv,noheader
}
Write-Output "--- SSD HEALTH (SMART-FIRST) ---"
$cdiPaths = @(
  "C:\Program Files\CrystalDiskInfo\DiskInfo64.exe",
  "C:\Program Files (x86)\CrystalDiskInfo\DiskInfo64.exe"
)
$cdiExe = $cdiPaths | Where-Object { Test-Path $_ } | Select-Object -First 1
$cdiTxt = if ($cdiExe) { Join-Path (Split-Path $cdiExe) "DiskInfo.txt" } else { $null }
if ($cdiExe) {
  try {
    Start-Process -FilePath $cdiExe -ArgumentList "/CopyExit" -Wait -WindowStyle Hidden -ErrorAction Stop
    if (Test-Path $cdiTxt) {
      Get-Content $cdiTxt | Select-String -Pattern '^\s*(Model|Drive Letter|Health Status|Temperature|Power On Hours|Host Writes)\s*:' | ForEach-Object { "  $($_.Line.Trim())" }
    }
  } catch {
    Write-Output "  CrystalDiskInfo export failed: $($_.Exception.Message)"
  }
} else {
  Get-PhysicalDisk | ForEach-Object {
    $rel = $_ | Get-StorageReliabilityCounter -ErrorAction SilentlyContinue
    $wearOut = if ($rel -and $rel.Wear -eq 0 -and -not $rel.PowerOnHours -and -not $rel.ReadErrorsTotal) {
      "UNREPORTED (check CrystalDiskInfo/smartctl)"
    } else {
      "$($rel.Wear)%"
    }
    Write-Output ("  Disk {0} | {1} | Health={2} | Wear={3} | Temp={4}C" -f $_.DeviceId, $_.FriendlyName, $_.HealthStatus, $wearOut, $rel.Temperature)
  }
}
"""
    print(run_ps(ps))

    brain_dir = os.path.join(os.path.expanduser("~"), ".gemini", "antigravity", "brain")
    if os.path.isdir(brain_dir):
        print("--- BLOATED AGENT TASK LOGS (>=50 MB, Issue #1641) ---")
        big_logs = []
        for dp, _, fns in os.walk(brain_dir):
            for fn in fns:
                if fn.startswith("task-") and fn.endswith(".log"):
                    fp = os.path.join(dp, fn)
                    try:
                        sz = os.path.getsize(fp)
                        if sz >= 50 * 1024 * 1024:
                            big_logs.append((sz / (1024 * 1024), os.path.relpath(fp, brain_dir)))
                    except OSError:
                        pass
        if not big_logs:
            print("  None >= 50 MB (healthy)")
        else:
            for mb, rel in sorted(big_logs, reverse=True)[:8]:
                print(f"  WARN {mb:6.1f} MB | {rel}")


def audit_disk(drives):
    home = os.path.expanduser("~")
    la = os.environ.get("LOCALAPPDATA", "")
    ro = os.environ.get("APPDATA", "")

    print("=== DRIVES ===")
    print(run_ps(r"""
Get-CimInstance Win32_LogicalDisk -Filter "DriveType=3" | ForEach-Object {
  $sz=[math]::Round($_.Size/1GB,2); $fr=[math]::Round($_.FreeSpace/1GB,2)
  "  $($_.DeviceID) Free $fr / $sz GB ($([math]::Round($fr/$sz*100,1))% free)"
}
"""))

    targets = [
        ("UserTemp", os.environ.get("TEMP", "")),
        ("WinTemp", r"C:\Windows\Temp"),
        ("WinUpdateDL", r"C:\Windows\SoftwareDistribution\Download"),
        ("CrashDumps", os.path.join(la, "CrashDumps")),
        ("uv_cache", os.path.join(la, "uv", "cache")),
        ("pip_cache", os.path.join(la, "pip", "cache")),
        ("npm_cache", os.path.join(la, "npm-cache")),
        ("pnpm_store", os.path.join(la, "pnpm", "store")),
        ("NVIDIA_DXCache", os.path.join(la, "NVIDIA", "DXCache")),
        ("CapCut_Apps", os.path.join(la, "CapCut", "Apps")),
        ("PlayGames_actual", os.path.join(la, "Google", "Play Games")),
        ("Adobe_Common", os.path.join(ro, "Adobe", "Common")),
        ("LMStudio", os.path.join(home, ".lmstudio")),
        ("Ollama", os.path.join(home, ".ollama")),
        ("HF_cache_KEEP_TTS", os.path.join(home, ".cache", "huggingface")),
        ("Downloads", os.path.join(home, "Downloads")),
        ("Arduino15_staging", os.path.join(la, "Arduino15", "staging")),
        ("Roblox_rbx_storage", os.path.join(la, "Roblox", "rbx-storage")),
        ("Roblox_Downloads", os.path.join(la, "Roblox", "Downloads")),
    ]
    print("\n=== KNOWN CACHES & HEAVY TARGETS (>=100 MB) ===")
    rows = []
    for name, p in targets:
        if p and os.path.exists(p):
            use_phys = name == "PlayGames_actual"
            sz, tr = dir_size_fast(p, physical=use_phys)
            if sz >= 100 * 1024 * 1024:
                rows.append((sz / 1e9, "+" if tr else "", name, p))
    for gb, tr, name, p in sorted(rows, reverse=True):
        print(f"  {gb:6.2f}{tr:1} GB | {name:<18} | {p}")

    cc = os.path.join(la, "CapCut", "Apps")
    if os.path.isdir(cc):
        vers = [d for d in os.listdir(cc) if os.path.isdir(os.path.join(cc, d))]
        if len(vers) > 1:
            print(f"\n[Multi-version bloat] CapCut Apps has {len(vers)} versions: {sorted(vers)}")

    ol_man = os.path.join(home, ".ollama", "models", "manifests")
    if os.path.isdir(ol_man):
        print("\n=== OLLAMA MODELS ===")
        for dp, _, fs in os.walk(ol_man):
            for f in fs:
                fp = os.path.join(dp, f)
                try:
                    d = json.load(open(fp, "r", encoding="utf-8"))
                    tot = sum(l.get("size", 0) for l in d.get("layers", [])) + d.get("config", {}).get("size", 0)
                    print(f"  {tot/1e9:6.2f} GB | {os.path.relpath(fp, ol_man).replace(os.sep, '/')}")
                except OSError:
                    pass

    cache_names = {
        "adobe premiere pro video previews",
        "adobe premiere pro audio previews",
        "adobe premiere pro auto-save",
        "adobe after effects auto-save",
        "media cache",
        "media cache files",
        "peak files",
        "cacheclip",
        "node_modules",
        ".venv",
        "venv",
    }
    for d in drives:
        root = d if d.endswith("\\") else f"{d.rstrip(':')}:\\"
        if not os.path.exists(root) or root.upper() == "C:\\":
            continue
        print(f"\n=== DRIVE {root} TOP DIRS & CACHES ===")
        top_rows = []
        with os.scandir(root) as it:
            for e in it:
                if e.is_symlink() or e.name in ("System Volume Information",):
                    continue
                try:
                    if e.is_file(follow_symlinks=False):
                        sz, tr = e.stat(follow_symlinks=False).st_size, False
                    else:
                        sz, tr = dir_size_fast(e.path, max_files=180000)
                    if sz >= 200 * 1024 * 1024:
                        top_rows.append((sz / 1e9, "+" if tr else "", e.name))
                except OSError:
                    pass
        for gb, tr, name in sorted(top_rows, reverse=True)[:12]:
            print(f"  {gb:6.2f}{tr:1} GB | {name}")

        found = []
        stack = [(root, 0)]
        while stack:
            cur, depth = stack.pop()
            try:
                with os.scandir(cur) as it:
                    for e in it:
                        if e.is_symlink() or not e.is_dir(follow_symlinks=False):
                            continue
                        nl = e.name.lower()
                        if nl in ("system volume information", "$recycle.bin", ".git"):
                            continue
                        if nl in cache_names:
                            sz, tr = dir_size_fast(e.path, max_files=60000)
                            if sz >= 150 * 1024 * 1024:
                                found.append((sz / 1e9, "+" if tr else "", e.path))
                            continue
                        if depth < 5:
                            stack.append((e.path, depth + 1))
            except OSError:
                pass
        if found:
            print(f"  -- Detected project caches (>=150 MB) on {root} --")
            for gb, tr, p in sorted(found, reverse=True)[:15]:
                print(f"    {gb:6.2f}{tr:1} GB | {p}")


def audit_dups(paths, min_mb: int):
    min_bytes = min_mb * 1024 * 1024
    by_size = collections.defaultdict(list)
    skip_dirs = {".git", "node_modules", ".venv", "venv", "$recycle.bin", "system volume information"}
    for root in paths:
        if not os.path.exists(root):
            continue
        for dp, dns, fns in os.walk(root):
            dns[:] = [d for d in dns if d.lower() not in skip_dirs]
            for fn in fns:
                fp = os.path.join(dp, fn)
                try:
                    if os.path.islink(fp):
                        continue
                    sz = os.path.getsize(fp)
                    if sz >= min_bytes:
                        by_size[sz].append(fp)
                except OSError:
                    pass

    print(f"=== FULL-SHA256 VERIFIED DUPLICATES (>={min_mb} MB) ===")
    dups = []
    for sz, cands in by_size.items():
        if len(cands) < 2:
            continue
        by_head = collections.defaultdict(list)
        for fp in cands:
            try:
                with open(fp, "rb") as f:
                    by_head[hashlib.md5(f.read(262144)).hexdigest()].append(fp)
            except OSError:
                pass
        for _, head_group in by_head.items():
            if len(head_group) < 2:
                continue
            by_full = collections.defaultdict(list)
            for fp in head_group:
                try:
                    by_full[sha256_file(fp)].append(fp)
                except OSError:
                    pass
            for _, exact in by_full.items():
                if len(exact) >= 2:
                    dups.append((sz * (len(exact) - 1) / 1e9, sz / 1e6, exact))

    if not dups:
        print("  None found.")
        return
    for waste, each_mb, ps in sorted(dups, reverse=True)[:15]:
        print(f"  Waste {waste:.2f} GB ({each_mb:.0f} MB x{len(ps)}, SHA256 exact):")
        for p in ps:
            print(f"    - {p}")


def main():
    ap = argparse.ArgumentParser(description="SWEEP read-only Windows perf, storage & SHA-256 duplicate auditor.")
    ap.add_argument("--mode", choices=["perf", "disk", "dups", "all"], default="perf")
    ap.add_argument("--drives", nargs="+", default=["C"], help="Drives to inspect in disk mode (e.g. C D)")
    ap.add_argument("--paths", nargs="+", default=[], help="Root paths for SHA-256 duplicate scan")
    ap.add_argument("--min-dup-mb", type=int, default=100, help="Minimum file size in MB for duplicate scan")
    args = ap.parse_args()

    if args.mode in ("perf", "all"):
        audit_perf()
    if args.mode in ("disk", "all"):
        audit_disk(args.drives)
    if args.mode in ("dups", "all"):
        scan_paths = args.paths or [os.path.join(os.path.expanduser("~"), "Downloads")]
        audit_dups(scan_paths, args.min_dup_mb)


if __name__ == "__main__":
    main()
