param([string]$InstallDir = '')
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$payload = Join-Path $here 'payload'

function Test-AppDir([string]$d) {
    if ([string]::IsNullOrWhiteSpace($d)) { return $false }
    return (Test-Path -LiteralPath (Join-Path $d 'skill\frontend\server.py')) -and (Test-Path -LiteralPath (Join-Path $d 'python\python.exe'))
}

if ([string]::IsNullOrWhiteSpace($InstallDir)) {
    $cands = New-Object System.Collections.Generic.List[string]
    $roots = @(
        'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall',
        'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall',
        'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall'
    )
    foreach ($root in $roots) {
        if (Test-Path $root) {
            Get-ChildItem $root -ErrorAction SilentlyContinue | ForEach-Object {
                try {
                    $p = Get-ItemProperty $_.PSPath -ErrorAction Stop
                    if ($p.DisplayName -like '*讲义生成器*' -and $p.InstallLocation) { $cands.Add([string]$p.InstallLocation) }
                } catch {}
            }
        }
    }
    if ($env:LOCALAPPDATA) { $cands.Add((Join-Path $env:LOCALAPPDATA 'LectureNotes')) }
    if ($env:USERPROFILE) { $cands.Add((Join-Path $env:USERPROFILE 'LectureNotes')) }
    foreach ($d in @('D:\LectureNotes', 'E:\LectureNotes', 'F:\LectureNotes')) { $cands.Add($d) }
    foreach ($c in $cands) { if (Test-AppDir $c) { $InstallDir = $c; break } }
}

if (-not (Test-AppDir $InstallDir)) {
    Add-Type -AssemblyName System.Windows.Forms
    $dlg = New-Object System.Windows.Forms.FolderBrowserDialog
    $dlg.Description = '请选择“讲义生成器”的安装文件夹（里面有 python、skill、launch.vbs 等）'
    if ($dlg.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) { Write-Host '已取消，没有修改任何文件。'; exit 2 }
    $InstallDir = $dlg.SelectedPath
    if (-not (Test-AppDir $InstallDir)) { Write-Host '这个文件夹不像是讲义生成器的安装目录（缺 python 或 skill）。没有修改任何文件。'; exit 3 }
}

$InstallDir = (Resolve-Path -LiteralPath $InstallDir).Path.TrimEnd('\')
Write-Host ('安装目录：' + $InstallDir)

$running = @()
try {
    $running = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
        $_.ExecutablePath -and $_.ExecutablePath.StartsWith($InstallDir, [System.StringComparison]::OrdinalIgnoreCase) -and $_.Name -match '^pythonw?\.exe$'
    })
} catch {}
if ($running.Count -gt 0) {
    Write-Host '检测到讲义生成器还在运行。请先关掉它的窗口，再重新双击 apply-update.bat。'
    exit 4
}
if (-not (Test-Path -LiteralPath $payload)) { Write-Host '补丁包不完整：缺少 payload 文件夹。'; exit 5 }

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$backup = Join-Path $InstallDir ('runtime\_patch_backup_' + $stamp)
New-Item -ItemType Directory -Force -Path $backup | Out-Null
Write-Host ('备份旧文件到：' + $backup)
foreach ($name in @('skill', 'README.txt', '使用说明.txt', 'uninstall.exe', 'launch.vbs')) {
    $src = Join-Path $InstallDir $name
    if (Test-Path -LiteralPath $src) { Copy-Item -LiteralPath $src -Destination $backup -Recurse -Force -ErrorAction SilentlyContinue }
}

# 用 robocopy 合并写入 skill 目录（保留安装目录里可能存在的额外文件；不触碰 runtime、python、tools）
$skillDst = Join-Path $InstallDir 'skill'
$skillSrc = Join-Path $payload 'skill'
robocopy $skillSrc $skillDst /E /IS /IT /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { Write-Host ('复制 skill 失败（robocopy 退出码 ' + $LASTEXITCODE + '）。备份在 ' + $backup); exit 5 }
foreach ($f in @('README.txt', '使用说明.txt', 'uninstall.exe', 'launch.vbs')) {
    $src = Join-Path $payload $f
    if (Test-Path -LiteralPath $src) { Copy-Item -LiteralPath $src -Destination (Join-Path $InstallDir $f) -Force }
}

# 清掉 skill 下的旧字节码缓存，避免新旧版本混用
Get-ChildItem -Path $skillDst -Directory -Recurse -Filter '__pycache__' -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
Get-ChildItem -Path $skillDst -File -Recurse -Include '*.pyc', '*.pyo' -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue

$manifestPath = Join-Path $here 'manifest.json'
if (-not (Test-Path -LiteralPath $manifestPath)) { Write-Host '补丁包不完整：缺少 manifest.json。'; exit 6 }
$manifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
$bad = 0
foreach ($prop in $manifest.PSObject.Properties) {
    $rel = $prop.Name
    $want = ([string]$prop.Value).ToUpper()
    $target = Join-Path $InstallDir ($rel -replace '/', '\')
    if (-not (Test-Path -LiteralPath $target)) { Write-Host ('缺少文件：' + $rel); $bad++; continue }
    $got = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash
    if ($got -ne $want) { Write-Host ('校验不一致：' + $rel); $bad++ }
}
if ($bad -gt 0) {
    Write-Host ('更新后有 ' + $bad + ' 个文件校验不一致。可以把备份目录里的旧文件拷回，或重新安装最新版安装包。')
    exit 7
}

Write-Host '更新完成：程序文件和说明已更新到最新版；runtime 用户数据没有动。'
Write-Host '请重新打开桌面/开始菜单里的「讲义生成器」使用。'
exit 0
