# ops/deploy.ps1 — workspace_hub 多端一键幂等部署脚本（v3.4 · 轻默认 + 进阶 Opt-in）
#
# 默认轻部署行为：
#   1. 写入/更新仓外本地指针 ~/.config/workspace-hub/local.json（单机允许 machine_id 留空；绝不覆盖 extra_roots / ignored_agy_orphans）
#   2. 幂等更新 PowerShell 7 与 PowerShell 5.1 双 $PROFILE 的 goto.ps1 挂载块（可用 -SkipProfile 跳过）
#
# 进阶显式 Opt-in（默认不启用，按需传参开启）：
#   -EnableGitGuard : 部署全局 Git 安全护栏 infra/git_guard/ -> ~/.config/git/（LF 归一化 + core.excludesfile & core.hooksPath）
#   -EnablePlugin   : 同步 workspace-navigator 插件（AGY 实目录 + DSH Junction）
#
# 用法示例：
#   pwsh -File ops/deploy.ps1 -WorkspaceRoot "D:\Workspace"
#   pwsh -File ops/deploy.ps1 -MachineId home -WorkspaceRoot "D:\Workspace" -EnableGitGuard -EnablePlugin

[CmdletBinding()]
param(
    [string]$MachineId = '',
    [string]$WorkspaceRoot = '',
    [switch]$EnableGitGuard,
    [switch]$EnablePlugin,
    [switch]$SkipProfile,
    [switch]$NonInteractive,
    [switch]$ForceWorktree,
    [switch]$SwitchHubRoot
)

$ErrorActionPreference = 'Stop'

$OpsDir  = $PSScriptRoot
$HubRoot = (Split-Path -Parent $OpsDir).TrimEnd('\', '/')

# Guard against accidentally deploying from an unmerged linked git worktree (.git is a file, not a directory)
if ((Test-Path -LiteralPath (Join-Path $HubRoot '.git') -PathType Leaf) -and (-not $ForceWorktree)) {
    throw "Refusing to run inside linked git worktree ($HubRoot). Switch to the main worktree root to run ops/deploy.ps1 (or pass -ForceWorktree only if intentional)."
}

# 1) Load or initialize ~/.config/workspace-hub/local.json (preserving existing machine-local overrides)
$LocalCfgDir  = Join-Path $HOME '.config\workspace-hub'
$LocalCfgPath = Join-Path $LocalCfgDir 'local.json'
$existingCfg  = $null
if (Test-Path -LiteralPath $LocalCfgPath) {
    try {
        $existingCfg = Get-Content -LiteralPath $LocalCfgPath -Raw -Encoding UTF8 | ConvertFrom-Json
    } catch {
        Write-Warning "现有 $LocalCfgPath 解析失败，将重新生成：$($_.Exception.Message)"
        $existingCfg = $null
    }
}

# Guard against accidentally hijacking an existing active hub_root (e.g. deploying from a template or copy)
$existingHubRaw = ''
if ($null -ne $existingCfg -and $null -ne $existingCfg.PSObject.Properties['hub_root'] -and $null -ne $existingCfg.hub_root) {
    $existingHubRaw = "$($existingCfg.hub_root)".Trim()
}
if (-not [string]::IsNullOrWhiteSpace($existingHubRaw) -and (Test-Path -LiteralPath $existingHubRaw -PathType Container)) {
    $normExistingHub = [System.IO.Path]::GetFullPath((Resolve-Path -LiteralPath $existingHubRaw).ProviderPath).TrimEnd('\', '/')
    $normCurrentHub  = [System.IO.Path]::GetFullPath((Resolve-Path -LiteralPath $HubRoot).ProviderPath).TrimEnd('\', '/')
    $isCaseSensitiveOs = ($PSVersionTable.PSVersion.Major -ge 6) -and ($IsLinux -or $IsMacOS)
    $hubCmp = if ($isCaseSensitiveOs) { [System.StringComparison]::Ordinal } else { [System.StringComparison]::OrdinalIgnoreCase }
    if (-not [string]::Equals($normExistingHub, $normCurrentHub, $hubCmp)) {
        if (-not $SwitchHubRoot) {
            throw "Refusing to overwrite existing hub_root ('$normExistingHub') with '$normCurrentHub'. 当前机器已绑定正式 hub_root，请回到该目录执行 ops/deploy.ps1；仅在确需迁移时显式传入 -SwitchHubRoot。"
        }
        Write-Warning "已显式传入 -SwitchHubRoot：即将把本机 hub_root 从 '$normExistingHub' 切换为 '$normCurrentHub'。"
    }
}

# Resolve WorkspaceRoot: param -> env -> existing local.json -> walk up 3 levels ONLY if parent is workspace_ops -> prompt/error
if ([string]::IsNullOrWhiteSpace($WorkspaceRoot)) {
    if ($env:WORKSPACE_ROOT -and (Test-Path -LiteralPath $env:WORKSPACE_ROOT)) {
        $WorkspaceRoot = $env:WORKSPACE_ROOT
    } elseif ($null -ne $existingCfg -and $existingCfg.workspace_root -and (Test-Path -LiteralPath $existingCfg.workspace_root)) {
        $WorkspaceRoot = "$($existingCfg.workspace_root)"
    } else {
        $parentDir = Split-Path -Parent $HubRoot
        if ($parentDir -and (Split-Path -Leaf $parentDir).ToLowerInvariant() -eq 'workspace_ops') {
            $cand = Split-Path -Parent (Split-Path -Parent $parentDir)
            if ($cand -and (Test-Path -LiteralPath $cand)) {
                $WorkspaceRoot = $cand
            }
        }
        if ([string]::IsNullOrWhiteSpace($WorkspaceRoot)) {
            if (-not $NonInteractive) {
                $inputWs = Read-Host '请输入工作区根目录 WORKSPACE_ROOT（例如 D:\Workspace；允许 hub 位于工作区外）'
                $WorkspaceRoot = $inputWs.Trim()
            } else {
                throw "无法自动推导 WORKSPACE_ROOT（当前 hub 不在 workspace_ops/ 子目录下且无现有 local.json）。请显式传入 -WorkspaceRoot 或设置环境变量 WORKSPACE_ROOT。"
            }
        }
    }
}
if ([string]::IsNullOrWhiteSpace($WorkspaceRoot) -or -not (Test-Path -LiteralPath $WorkspaceRoot)) {
    throw "无效的 WorkspaceRoot '$WorkspaceRoot'：目录不存在。请先创建目录或通过 -WorkspaceRoot 指定正确路径。"
}
$WorkspaceRoot = (Resolve-Path -LiteralPath $WorkspaceRoot).Path.TrimEnd('\', '/')

# Resolve short MachineId (single-machine mode allows empty; never fall back to raw COMPUTERNAME!)
$explicitMachineId = $PSBoundParameters.ContainsKey('MachineId')
$reservedMachineIds = @('local', 'default', 'unconfigured')
if ($explicitMachineId) {
    $MachineId = $MachineId.Trim()
    if (
        [string]::IsNullOrWhiteSpace($MachineId) -or
        $MachineId -notmatch '^[a-zA-Z0-9_-]{2,24}$' -or
        ($reservedMachineIds -contains $MachineId.ToLowerInvariant())
    ) {
        throw "无效的 machine_id '$MachineId'。请通过 -MachineId 指定 2~24 位字母/数字/短横线/下划线短名（如 home / company），且禁止使用占位词 local / default / unconfigured。"
    }
} else {
    if ($null -ne $existingCfg -and -not [string]::IsNullOrWhiteSpace("$($existingCfg.machine_id)")) {
        $MachineId = "$($existingCfg.machine_id)".Trim()
    } elseif (-not [string]::IsNullOrWhiteSpace($env:WORKSPACE_MACHINE)) {
        $MachineId = $env:WORKSPACE_MACHINE.Trim()
        if ($MachineId -notmatch '^[a-zA-Z0-9_-]{2,24}$' -or ($reservedMachineIds -contains $MachineId.ToLowerInvariant())) {
            throw "无效的环境变量 WORKSPACE_MACHINE '$MachineId'。请设置为 2~24 位合法短名（且不可为 local / default / unconfigured）。"
        }
    } else {
        $MachineId = ''
    }
}

# Preserve machine-specific fields from existing local.json
$extraRoots = @()
if ($null -ne $existingCfg -and $null -ne $existingCfg.extra_roots) {
    $extraRoots = @($existingCfg.extra_roots | ForEach-Object { "$_" } | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
}

$ignoredOrphans = @()
if ($null -ne $existingCfg -and $null -ne $existingCfg.ignored_agy_orphans) {
    $ignoredOrphans = @($existingCfg.ignored_agy_orphans | ForEach-Object { "$_" } | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
}

$sourceGitPref = ''
if ($null -ne $existingCfg -and -not [string]::IsNullOrWhiteSpace("$($existingCfg.sourcegit_pref_path)")) {
    $sourceGitPref = "$($existingCfg.sourcegit_pref_path)"
} else {
    $wsDrive = [System.IO.Path]::GetPathRoot($WorkspaceRoot).TrimEnd('\')
    $sgCandidates = New-Object System.Collections.Generic.List[string]
    if (-not [string]::IsNullOrWhiteSpace($wsDrive)) {
        $sgCandidates.Add((Join-Path $wsDrive 'App_Data\Portable_Tools\SourceGit\data\preference.json'))
    }
    if (-not [string]::IsNullOrWhiteSpace($env:APPDATA)) {
        $sgCandidates.Add((Join-Path $env:APPDATA 'SourceGit\preference.json'))
    }
    foreach ($cand in $sgCandidates) {
        if ($cand -and (Test-Path -LiteralPath $cand)) {
            $sourceGitPref = $cand
            break
        }
    }
}

$localPayload = [ordered]@{
    machine_id          = $MachineId
    workspace_root      = $WorkspaceRoot
    hub_root            = $HubRoot
    extra_roots         = $extraRoots
    sourcegit_pref_path = $sourceGitPref
    ignored_agy_orphans = $ignoredOrphans
}

New-Item -ItemType Directory -Force -Path $LocalCfgDir | Out-Null
$jsonOut = ($localPayload | ConvertTo-Json -Depth 5) -replace "`r`n", "`n"
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($LocalCfgPath, $jsonOut + "`n", $utf8NoBom)
$machineLabel = if ([string]::IsNullOrWhiteSpace($MachineId)) { '<single-machine/unconfigured>' } else { $MachineId }
Write-Host "[1/4] Local config updated : $LocalCfgPath (machine_id=$machineLabel)" -ForegroundColor Green

# 2) Optional: Deploy global infra/git_guard/ -> ~/.config/git/ (strict LF normalization, preserves local_patterns.json)
if ($EnableGitGuard) {
    $GuardSrc = Join-Path $HubRoot 'infra\git_guard'
    $GitCfg   = Join-Path $HOME '.config\git'
    $HooksDst = Join-Path $GitCfg 'hooks'
    New-Item -ItemType Directory -Force -Path $HooksDst | Out-Null

    $guardFiles = @(
        'ignore',
        'hooks\pre-commit',
        'hooks\pre_commit_secret_guard.py',
        'hooks\pre-push',
        'hooks\pre_push_guard.py'
    )
    foreach ($rel in $guardFiles) {
        $src = Join-Path $GuardSrc $rel
        $dst = Join-Path $GitCfg $rel
        if (-not (Test-Path -LiteralPath $src)) {
            throw "Missing git_guard template: $src"
        }
        $rawText = [System.IO.File]::ReadAllText($src, $utf8NoBom) -replace "`r`n", "`n"
        # Ensure repo copy itself is LF-clean and installed copy is byte-identical LF
        [System.IO.File]::WriteAllText($dst, $rawText, $utf8NoBom)
    }

    $IgnorePosix = (Join-Path $GitCfg 'ignore') -replace '\\', '/'
    $HooksPosix  = $HooksDst -replace '\\', '/'
    git config --global core.excludesfile "$IgnorePosix"
    git config --global core.hooksPath "$HooksPosix"
    Write-Host "[2/4] Global git_guard deployed (5 files LF-normalized): $GitCfg" -ForegroundColor Green
} else {
    Write-Host '[2/4] Global git_guard skipped (light default; pass -EnableGitGuard to opt in)' -ForegroundColor DarkGray
}

# 3) Optional: Sync workspace-navigator plugin (AGY real dir + DSH junction)
if ($EnablePlugin) {
    $syncScript = Join-Path $HubRoot 'plugins\workspace-navigator\sync_plugin.ps1'
    if (-not (Test-Path -LiteralPath $syncScript)) {
        throw "Missing sync_plugin.ps1: $syncScript"
    }
    & $syncScript
    Write-Host '[3/4] Navigator plugin synced' -ForegroundColor Green
} else {
    Write-Host '[3/4] Navigator plugin skipped (light default; pass -EnablePlugin to opt in)' -ForegroundColor DarkGray
}

# 4) Idempotently update both PowerShell 7 and PowerShell 5.1 $PROFILE
if (-not $SkipProfile) {
    $docsDir  = [Environment]::GetFolderPath('MyDocuments')
    if ([string]::IsNullOrWhiteSpace($docsDir)) {
        throw "无法更新 PowerShell Profile：[Environment]::GetFolderPath('MyDocuments') 返回空路径。请在完整用户会话中运行，或显式传入 -SkipProfile。"
    }
    $gotoPath = Join-Path $HubRoot 'ops\goto.ps1'
    $startMark = '# >>> workspace-goto >>>'
    $endMark   = '# <<< workspace-goto <<<'
    $block     = "$startMark`r`n. `"$gotoPath`"`r`n$endMark"

    $profiles = @(
        (Join-Path $docsDir 'PowerShell\Microsoft.PowerShell_profile.ps1'),
        (Join-Path $docsDir 'WindowsPowerShell\Microsoft.PowerShell_profile.ps1')
    )
    foreach ($prof in $profiles) {
        $profDir = Split-Path -Parent $prof
        New-Item -ItemType Directory -Force -Path $profDir | Out-Null
        if (Test-Path -LiteralPath $prof) {
            $content = Get-Content -LiteralPath $prof -Raw -Encoding UTF8
            $pattern = [regex]::Escape($startMark) + '[\s\S]*?' + [regex]::Escape($endMark)
            if ([regex]::IsMatch($content, $pattern)) {
                $newContent = [regex]::Replace($content, $pattern, $block)
            } else {
                $sep = if ($content.EndsWith("`n")) { "`r`n" } else { "`r`n`r`n" }
                $newContent = $content + $sep + $block + "`r`n"
            }
        } else {
            $newContent = $block + "`r`n"
        }
        [System.IO.File]::WriteAllText($prof, $newContent, $utf8NoBom)
    }
    Write-Host "[4/4] PowerShell 7 + 5.1 profiles updated idempotently ($docsDir)" -ForegroundColor Green
} else {
    Write-Host '[4/4] PowerShell profiles skipped (-SkipProfile)' -ForegroundColor Yellow
}

Write-Host ''
Write-Host '=== 部署完成 · 下一步动作 ===' -ForegroundColor Cyan
$stepNo = 1
if ($EnablePlugin) {
    Write-Host ("{0}. 如使用 Antigravity（AGY），请立即【刷新 / 重启 workspace-navigator MCP Server】以加载最新服务端代码。" -f $stepNo) -ForegroundColor Yellow
    $stepNo++
}
if (-not $SkipProfile) {
    Write-Host ("{0}. 新开 PowerShell 终端即可使用 goto（支持 -Domain / -Zone / -All / -PrintPath）。" -f $stepNo) -ForegroundColor Cyan
    $stepNo++
}
Write-Host ("{0}. 运行以下只读体检命令完成验收：" -f $stepNo) -ForegroundColor Cyan
Write-Host "   py -3 -B `"$HubRoot\ops\check_workspace.py`"" -ForegroundColor White
if (-not [string]::IsNullOrWhiteSpace($MachineId)) {
    Write-Host "   py -3 -B `"$HubRoot\ops\check_workspace.py`" --update-snapshots" -ForegroundColor White
}
if (-not $EnableGitGuard -or -not $EnablePlugin) {
    Write-Host '提示：当前为轻量默认部署；如需全局 git_guard 或导航面板，请显式传入 -EnableGitGuard / -EnablePlugin。' -ForegroundColor DarkGray
}
