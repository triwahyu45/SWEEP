# Read-only Windows cache & temp age-guarded audit (NEVER deletes files automatically)
# Uses >6h age guard so active renders, Python jobs, or Sunshine temp files are flagged safely.
# Reminder: Windows Get-StorageReliabilityCounter can report placeholder Wear=0 on some NVMe
# controllers; always verify real SSD SMART Percentage Used via CrystalDiskInfo
# (`DiskInfo64.exe /CopyExit` -> DiskInfo.txt) or `smartctl -a` before declaring a drive 100% healthy.

param(
    [int]$MinAgeHours = 6,
    [int]$MaxDepth = 4
)

$cutoff = (Get-Date).AddHours(-$MinAgeHours)
$targets = @(
    @{ Path = "$env:LOCALAPPDATA\Temp";       Note = "User Temp (skip active <${MinAgeHours}h)" },
    @{ Path = "$env:WINDIR\Temp";             Note = "Windows Temp (exclude sunshine-* if running)" },
    @{ Path = "$env:LOCALAPPDATA\pip\Cache";  Note = "pip wheel cache" },
    @{ Path = "$env:LOCALAPPDATA\npm-cache";  Note = "npm cache" },
    @{ Path = "$env:LOCALAPPDATA\CrashDumps"; Note = "App crash dumps" },
    @{ Path = "$env:LOCALAPPDATA\NVIDIA\DXCache"; Note = "NVIDIA shader cache" }
)

Write-Output ("=== Read-Only Cache Audit (age guard >{0}h, cutoff {1:yyyy-MM-dd HH:mm}) ===" -f $MinAgeHours, $cutoff)
$totalOld = 0
foreach ($item in $targets) {
    $t = $item.Path
    if (-not (Test-Path $t)) { continue }
    $files = Get-ChildItem $t -File -Recurse -Depth $MaxDepth -Force -ErrorAction SilentlyContinue
    $allBytes = ($files | Measure-Object Length -Sum).Sum
    $oldBytes = ($files | Where-Object { $_.LastWriteTime -lt $cutoff } | Measure-Object Length -Sum).Sum
    $totalOld += [double]$oldBytes
    Write-Output ("{0,8:N1} MB total | {1,8:N1} MB >{2}h | {3} ({4})" -f ($allBytes / 1MB), ($oldBytes / 1MB), $MinAgeHours, $t, $item.Note)
}
Write-Output ("Reclaimable candidate total (>{0}h, read-only): {1:N2} GB" -f $MinAgeHours, ($totalOld / 1GB))
Write-Output "Note: Protect ~/.cache/huggingface (Whisper/TTS/CV weights) and confirm approvals before deleting."
