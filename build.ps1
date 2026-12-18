$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$app = Join-Path $root 'tvmanager'
New-Item -ItemType Directory -Force -Path (Join-Path $app 'wizard') | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $app 'app\ui\images') | Out-Null

# 1. 生成图标（仓库不存放二进制 PNG，克隆后由脚本生成）
$icon256 = Join-Path $app 'ICON_256.PNG'
$icon64 = Join-Path $app 'ICON.PNG'
$uiIcon256 = Join-Path $app 'app\ui\images\icon_256.png'
$uiIcon64 = Join-Path $app 'app\ui\images\icon_64.png'
if (-not (Test-Path $icon256) -or -not (Test-Path $icon64)) {
    & python (Join-Path $root 'scripts\make_icons.py') (Join-Path $root 'assets')
    if ($LASTEXITCODE -ne 0) { throw 'icon generation failed' }
    Copy-Item (Join-Path $root 'assets\icon-256.png') $icon256 -Force
    Copy-Item (Join-Path $root 'assets\icon-64.png') $icon64 -Force
}
New-Item -ItemType Directory -Force -Path (Split-Path $uiIcon256) | Out-Null
if (-not (Test-Path $uiIcon256)) { Copy-Item $icon256 $uiIcon256 -Force }
if (-not (Test-Path $uiIcon64)) { Copy-Item $icon64 $uiIcon64 -Force }

# 2. 下载官方 fnpack（Windows）
$fnpack = Join-Path $root 'fnpack.exe'
if (-not (Test-Path $fnpack)) {
    Write-Host 'Downloading fnpack 1.3.4 ...'
    Invoke-WebRequest -Uri 'https://static2.fnnas.com/fnpack/fnpack-1.3.4-windows-amd64' -OutFile $fnpack
}

# 3. 清理缓存
Get-ChildItem -Recurse -Force $app -Include '*.pyc' | Remove-Item -Force -ErrorAction SilentlyContinue
Get-ChildItem -Recurse -Force $app -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue

# 4. 打包并补齐 Linux 可执行权限
Push-Location $app
try {
    Remove-Item -Force '.\tvmanager.fpk' -ErrorAction SilentlyContinue
    & $fnpack build --nosign
    if ($LASTEXITCODE -ne 0) { throw 'fnpack build failed' }
    & python (Join-Path $root 'fix_fpk_modes.py') (Join-Path $app 'tvmanager.fpk')
    if ($LASTEXITCODE -ne 0) { throw 'fix_fpk_modes failed' }
    Get-Item '.\tvmanager.fpk' | Select-Object FullName, Length, LastWriteTime
} finally {
    Pop-Location
}
