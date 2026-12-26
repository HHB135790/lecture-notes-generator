param(
  [int]$ParentPid = 0,
  [string]$ApplyDir = '',
  [string]$InstallDir = '',
  [string]$LogPath = '',
  [string]$FlagPath = '',
  [switch]$NoRestart
)
$ErrorActionPreference = 'Stop'
function Write-Log([string]$m) {
  try { Add-Content -LiteralPath $LogPath -Value ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + ' ' + $m) -Encoding UTF8 } catch {}
}
Write-Log "helper start parent=$ParentPid apply=$ApplyDir install=$InstallDir"
try {
  if ($ParentPid -gt 0) {
    $deadline = (Get-Date).AddSeconds(35)
    while ((Get-Date) -lt $deadline) {
      if (-not (Get-Process -Id $ParentPid -ErrorAction SilentlyContinue)) { break }
      Start-Sleep -Milliseconds 250
    }
    if (Get-Process -Id $ParentPid -ErrorAction SilentlyContinue) {
      Write-Log 'parent still alive after 35s, abort without changing files'
      exit 3
    }
  }
  $apply = Join-Path $ApplyDir 'apply-update.ps1'
  if (-not (Test-Path -LiteralPath $apply)) { Write-Log "missing apply script: $apply"; exit 2 }
  $ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
  $out = & $ps -NoProfile -ExecutionPolicy Bypass -File $apply -InstallDir $InstallDir 2>&1
  $rc = $LASTEXITCODE
  if ($out) {
    try { Add-Content -LiteralPath $LogPath -Value (($out | Out-String).Trim()) -Encoding UTF8 } catch {}
  }
  Write-Log "apply exit code=$rc"
  if ($rc -ne 0) { Write-Log "apply failed rc=$rc" }
  if ($FlagPath -and (Test-Path -LiteralPath $FlagPath)) {
    try { Remove-Item -LiteralPath $FlagPath -Force; Write-Log 'removed restart flag before relaunch' } catch { Write-Log ("remove flag error " + $_.Exception.Message) }
  }
} catch {
  Write-Log ("ERROR " + $_.Exception.Message)
}
if (-not $NoRestart) {
  try {
    $vbs = Join-Path $InstallDir 'launch.vbs'
    if (Test-Path -LiteralPath $vbs) {
      Start-Process -FilePath (Join-Path $env:SystemRoot 'System32\wscript.exe') -ArgumentList ('"' + $vbs + '"') -WorkingDirectory $InstallDir -WindowStyle Hidden
      Write-Log 'relaunched via launch.vbs'
    } else {
      $py = Join-Path $InstallDir 'python\pythonw.exe'
      $sc = Join-Path $InstallDir 'skill\frontend\desktop.py'
      if ((Test-Path -LiteralPath $py) -and (Test-Path -LiteralPath $sc)) {
        Start-Process -FilePath $py -ArgumentList ('"' + $sc + '"') -WorkingDirectory $InstallDir -WindowStyle Hidden
        Write-Log 'relaunched via pythonw desktop.py'
      } else {
        Write-Log 'relaunch skipped: launch.vbs / pythonw not found'
      }
    }
  } catch {
    Write-Log ("relaunch error " + $_.Exception.Message)
  }
}
Write-Log 'helper end'
exit 0
