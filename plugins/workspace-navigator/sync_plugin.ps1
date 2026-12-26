# plugins/workspace-navigator/sync_plugin.ps1
# 同步/挂载 workspace-navigator 到 Antigravity（实目录 MCP App + 手动 Skill）与 DSH（NTFS Junction）
# 推荐直接通过仓库根目录 `ops/deploy.ps1 -EnablePlugin` 统一调用本脚本。

[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'

$PluginSrc = $PSScriptRoot
$SkillSrc  = Join-Path $PluginSrc 'skills\workspace-navigator'

$RuntimeFiles = @(
    'plugin.json',
    'mcp_config.json',
    'README.md',
    'assets\logo.svg',
    'server\nav_mcp_server.py',
    'ui\dist\panel.html',
    'skills\workspace-navigator\SKILL.md'
)

foreach ($rel in $RuntimeFiles) {
    $srcPath = Join-Path $PluginSrc $rel
    if (-not (Test-Path -LiteralPath $srcPath)) {
        throw "Missing required plugin file: $srcPath (if panel.html is missing, run 'npm run build' in ui/)"
    }
}

# 1) Antigravity Plugin (real directory synced from repo SSOT; AGY LS skips NTFS Junctions under plugins/)
$AgyHome       = Join-Path $HOME '.gemini'
$AgyPluginsDir = Join-Path $AgyHome 'config\plugins'
$AgyTarget     = Join-Path $AgyPluginsDir 'workspace-navigator'
if (Test-Path -LiteralPath $AgyHome) {
    New-Item -ItemType Directory -Force -Path $AgyPluginsDir | Out-Null
    if (Test-Path -LiteralPath $AgyTarget) {
        $item = Get-Item -LiteralPath $AgyTarget -Force
        if ($item.LinkType) {
            [System.IO.Directory]::Delete($AgyTarget)
        } else {
            $keep = @{}
            foreach ($rel in $RuntimeFiles) { $keep[(Join-Path $AgyTarget $rel).ToLowerInvariant()] = $true }
            Get-ChildItem -LiteralPath $AgyTarget -Recurse -File -Force | ForEach-Object {
                if (-not $keep.ContainsKey($_.FullName.ToLowerInvariant())) {
                    Remove-Item -LiteralPath $_.FullName -Force
                }
            }
        }
    }

    foreach ($rel in $RuntimeFiles) {
        $srcPath = Join-Path $PluginSrc $rel
        $dstPath = Join-Path $AgyTarget $rel
        $dstDir  = Split-Path -Path $dstPath -Parent
        New-Item -ItemType Directory -Force -Path $dstDir | Out-Null
        Copy-Item -LiteralPath $srcPath -Destination $dstPath -Force
    }
    Write-Host "[OK] AGY Plugin synced (real dir, $($RuntimeFiles.Count) files): $AgyTarget" -ForegroundColor Green
} else {
    Write-Host "[SKIP] AGY home not found ($AgyHome); skipped AGY plugin sync." -ForegroundColor Yellow
}

# 2) DSH / Shared Agents Skill (NTFS Junction to the exact same SKILL.md directory in repo)
$DshSkillsDir = Join-Path $HOME '.agents\skills'
$DshLink      = Join-Path $DshSkillsDir 'workspace-navigator'
if ((Test-Path -LiteralPath (Join-Path $HOME '.dsh')) -or (Test-Path -LiteralPath (Join-Path $HOME '.agents'))) {
    New-Item -ItemType Directory -Force -Path $DshSkillsDir | Out-Null
    if (Test-Path -LiteralPath $DshLink) {
        $dshItem = Get-Item -LiteralPath $DshLink -Force
        if ($dshItem.LinkType) {
            [System.IO.Directory]::Delete($DshLink)
        } else {
            throw "Refusing to delete non-junction directory at $DshLink; please inspect manually."
        }
    }
    New-Item -ItemType Junction -Path $DshLink -Target $SkillSrc | Out-Null
    Write-Host "[OK] DSH Skill linked (Junction): $DshLink -> $SkillSrc" -ForegroundColor Green
} else {
    Write-Host "[SKIP] ~/.dsh and ~/.agents not found; skipped DSH skill junction." -ForegroundColor Yellow
}
