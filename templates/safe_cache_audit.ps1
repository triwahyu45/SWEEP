# Read-only Windows cache size audit (NEVER deletes files automatically)
$targets = @(
    "$env:LOCALAPPDATA\Temp",
    "$env:LOCALAPPDATA\pip\Cache",
    "$env:LOCALAPPDATA\npm-cache",
    "$env:USERPROFILE\.cache"
)
foreach ($t in $targets) {
    if (Test-Path $t) {
        $bytes = (Get-ChildItem $t -Recurse -File -Force -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum
        $mb = [math]::Round(($bytes / 1MB), 1)
        Write-Output ("{0,8} MB  {1}" -f $mb, $t)
    }
}
