param(
  [ValidateSet('list', 'unpin-unkept')]
  [string]$Action = 'list',
  [string]$KeepNames = ''
)

$sh = New-Object -ComObject Shell.Application
$qaClsid = 'shell:::{679f85cb-0220-4080-b29b-5540cc05aab6}'

function Get-QuickAccessItems {
  $qa = $sh.Namespace($qaClsid)
  $out = @()
  foreach ($item in $qa.Items()) {
    $verb = $item.Verbs() | Where-Object { ($_.Name -replace '&','') -match 'Unpin from Quick access|Unpin from Home' } | Select-Object -First 1
    $out += [pscustomobject]@{
      Item     = $item
      Name     = $item.Name
      Path     = $item.Path
      IsPinned = [bool]$verb
      Verb     = $verb
    }
  }
  return $out
}

if ($Action -eq 'list') {
  $i = 0
  foreach ($row in (Get-QuickAccessItems)) {
    $i++
    $tag = if ($row.IsPinned) { 'PINNED' } else { 'FREQ  ' }
    Write-Output ("{0,2}. [{1}] {2}  -->  {3}" -f $i, $tag, $row.Name, $row.Path)
  }
  exit 0
}

if ([string]::IsNullOrWhiteSpace($KeepNames)) {
  Write-Error "Refusing to unpin without explicit -KeepNames list."
  exit 1
}

$keep = $KeepNames -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ -ne '' }
$totalUnpinned = 0

for ($round = 1; $round -le 6; $round++) {
  $rows = Get-QuickAccessItems | Where-Object { $_.IsPinned -and ($keep -notcontains $_.Name) }
  if (-not $rows -or $rows.Count -eq 0) { break }
  Write-Output "Round ${round}: unpinning $($rows.Count) item(s)..."
  foreach ($r in $rows) {
    $r.Verb.DoIt()
    $totalUnpinned++
  }
  Start-Sleep -Milliseconds 500
}

Write-Output "Total unpinned: $totalUnpinned"
Write-Output "--- REMAINING QUICK ACCESS ---"
$i = 0
foreach ($row in (Get-QuickAccessItems)) {
  $i++
  $tag = if ($row.IsPinned) { 'PINNED' } else { 'FREQ  ' }
  Write-Output ("{0,2}. [{1}] {2}  -->  {3}" -f $i, $tag, $row.Name, $row.Path)
}
