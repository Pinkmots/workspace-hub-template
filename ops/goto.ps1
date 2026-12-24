# ops/goto.ps1 — 基于 registry/projects.yaml (v3) 的工作区快捷跳转工具
#
# 启用方式（推荐使用 ops/deploy.ps1 自动幂等写入 PS 7 + PS 5.1 双 $PROFILE）：
#   . "<hub_root>\ops\goto.ps1"
#
# 直接调用示例：
#   .\ops\goto.ps1 -List
#   .\ops\goto.ps1 -List -All
#   .\ops\goto.ps1 -List -Domain active -Zone dev
#   .\ops\goto.ps1 hub
#   .\ops\goto.ps1 -PrintPath hub

[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [string]$Target,

    [Alias('l')]
    [switch]$List,

    [Alias('a')]
    [switch]$All,

    [ValidateSet('', 'hub', 'queue', 'active')]
    [string]$Domain = '',

    [string]$Zone = '',

    [Alias('p')]
    [switch]$PrintPath
)

$script:GotoOpsDir = $PSScriptRoot
$script:LocalConfigPath = Join-Path $HOME '.config\workspace-hub\local.json'

function script:Get-LocalHubConfig {
    if (Test-Path -LiteralPath $script:LocalConfigPath) {
        try {
            return (Get-Content -LiteralPath $script:LocalConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json)
        } catch {
            return $null
        }
    }
    return $null
}

function script:Resolve-WorkspaceRoot {
    if ($env:WORKSPACE_ROOT -and (Test-Path -LiteralPath $env:WORKSPACE_ROOT)) {
        return $env:WORKSPACE_ROOT.TrimEnd('\', '/')
    }
    $cfg = script:Get-LocalHubConfig
    if ($null -ne $cfg -and $cfg.workspace_root -and (Test-Path -LiteralPath $cfg.workspace_root)) {
        return "$($cfg.workspace_root)".TrimEnd('\', '/')
    }
    $hubDir = Split-Path -Parent $script:GotoOpsDir
    $wsOps = Split-Path -Parent $hubDir
    if ($wsOps -and (Split-Path -Leaf $wsOps).ToLowerInvariant() -eq 'workspace_ops') {
        $envDir = Split-Path -Parent $wsOps
        $wsFallback = Split-Path -Parent $envDir
        if ($wsFallback -and (Test-Path -LiteralPath $wsFallback)) {
            return $wsFallback.TrimEnd('\', '/')
        }
    }
    return 'D:\Workspace'
}

function script:Resolve-HubRoot {
    if ($env:WORKSPACE_HUB_ROOT) {
        $envReg = Join-Path $env:WORKSPACE_HUB_ROOT 'registry\projects.yaml'
        if (Test-Path -LiteralPath $envReg) { return $env:WORKSPACE_HUB_ROOT.TrimEnd('\', '/') }
    }
    $relHub = Split-Path -Parent $script:GotoOpsDir
    if (Test-Path -LiteralPath (Join-Path $relHub 'registry\projects.yaml')) {
        return $relHub.TrimEnd('\', '/')
    }
    $cfg = script:Get-LocalHubConfig
    if ($null -ne $cfg -and $cfg.hub_root) {
        $cfgHub = "$($cfg.hub_root)".TrimEnd('\', '/')
        if (Test-Path -LiteralPath (Join-Path $cfgHub 'registry\projects.yaml')) {
            return $cfgHub
        }
    }
    $wsRoot = script:Resolve-WorkspaceRoot
    return (Join-Path $wsRoot '40_Env\workspace_ops\workspace_hub').TrimEnd('\', '/')
}

function script:Resolve-RegistryPath {
    $hubRoot = script:Resolve-HubRoot
    return Join-Path $hubRoot 'registry\projects.yaml'
}

function script:Get-PlacementZoneMaps {
    param([string]$HubRoot)
    $dirToKey = @{}
    $zoneKeys = New-Object System.Collections.Generic.List[string]
    $plcPath = Join-Path $HubRoot 'registry\placement.json'
    if (Test-Path -LiteralPath $plcPath) {
        try {
            $plc = Get-Content -LiteralPath $plcPath -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($null -ne $plc -and $null -ne $plc.zones) {
                foreach ($z in @($plc.zones)) {
                    $k = "$($z.key)".Trim()
                    $d = "$($z.dir)".Trim()
                    if ($k -and $d) {
                        $dirToKey[$d.ToLowerInvariant()] = $k
                        if (-not $zoneKeys.Contains($k)) {
                            $zoneKeys.Add($k)
                        }
                    }
                }
            }
        } catch {
            $dirToKey = @{}
            $zoneKeys.Clear()
        }
    }
    if ($dirToKey.Count -eq 0) {
        $defaults = @(
            @('00_inbox', 'inbox'),
            @('10_work', 'work'),
            @('20_dev', 'dev'),
            @('30_knowledge', 'knowledge'),
            @('40_env', 'env'),
            @('90_archive', 'archive')
        )
        foreach ($pair in $defaults) {
            $dirToKey[$pair[0]] = $pair[1]
            $zoneKeys.Add($pair[1])
        }
    }
    return [pscustomobject]@{
        DirToKey = $dirToKey
        ZoneKeys = $zoneKeys.ToArray()
    }
}

function script:Get-RelUnderWorkspace {
    param(
        [string]$FullPath,
        [string]$WorkspaceRoot
    )
    if ([string]::IsNullOrWhiteSpace($FullPath) -or [string]::IsNullOrWhiteSpace($WorkspaceRoot)) {
        return $null
    }
    try {
        $fullNorm = [System.IO.Path]::GetFullPath($FullPath).TrimEnd('\', '/')
        $wsNorm   = [System.IO.Path]::GetFullPath($WorkspaceRoot).TrimEnd('\', '/')
        if ($fullNorm.Equals($wsNorm, [System.StringComparison]::OrdinalIgnoreCase)) {
            return ''
        }
        $prefix = $wsNorm + '\'
        if ($fullNorm.StartsWith($prefix, [System.StringComparison]::OrdinalIgnoreCase)) {
            return ($fullNorm.Substring($prefix.Length) -replace '\\', '/')
        }
        return $null
    } catch {
        return $null
    }
}

function script:Resolve-ProjectPath {
    param(
        [psobject]$Project,
        [string]$WorkspaceRoot,
        [string]$HubRoot,
        [string]$HubDeclaredRel = ''
    )
    $pidLow = "$($Project.id)".Trim().ToLowerInvariant()
    if ($pidLow -eq 'workspace_hub') {
        return [System.IO.Path]::GetFullPath($HubRoot).TrimEnd('\', '/')
    }

    $rel = ("$($Project.path)" -replace '\\', '/').Trim('/')
    $domLow = "$($Project.domain)".Trim().ToLowerInvariant()
    if ($domLow -eq 'hub') {
        $decl = ($HubDeclaredRel -replace '\\', '/').Trim('/')
        if ($decl -and $rel.ToLowerInvariant().StartsWith($decl.ToLowerInvariant() + '/')) {
            $subRel = $rel.Substring($decl.Length + 1)
            return [System.IO.Path]::GetFullPath((Join-Path $HubRoot ($subRel -replace '/', '\'))).TrimEnd('\', '/')
        }
        if ($rel) {
            $candInHub = Join-Path $HubRoot ($rel -replace '/', '\')
            if (Test-Path -LiteralPath $candInHub) {
                return [System.IO.Path]::GetFullPath($candInHub).TrimEnd('\', '/')
            }
        }
    }

    return [System.IO.Path]::GetFullPath((Join-Path $WorkspaceRoot ($rel -replace '/', '\'))).TrimEnd('\', '/')
}

function script:Get-ZoneFromPath {
    param(
        [string]$RelPath,
        [hashtable]$DirToKey
    )
    if ([string]::IsNullOrWhiteSpace($RelPath)) {
        return 'other'
    }
    $head = (($RelPath -replace '\\', '/').Trim('/') -split '/')[0].ToLowerInvariant()
    if ($null -ne $DirToKey -and $DirToKey.ContainsKey($head)) {
        return $DirToKey[$head]
    }
    return 'other'
}

function script:Strip-YamlInlineComment {
    param([string]$Text)
    $inSingle = $false
    $inDouble = $false
    for ($i = 0; $i -lt $Text.Length; $i++) {
        $ch = $Text[$i]
        if ($ch -eq "'" -and -not $inDouble) {
            $inSingle = -not $inSingle
        } elseif ($ch -eq '"' -and -not $inSingle) {
            $inDouble = -not $inDouble
        } elseif ($ch -eq '#' -and -not $inSingle -and -not $inDouble) {
            if ($i -eq 0 -or [char]::IsWhiteSpace($Text[$i - 1])) {
                return $Text.Substring(0, $i).Trim()
            }
        }
    }
    return $Text.Trim()
}

function script:Parse-YamlScalar {
    param([string]$Raw)
    $v = (script:Strip-YamlInlineComment $Raw).Trim()
    if ($v.Length -ge 2) {
        if (($v.StartsWith('"') -and $v.EndsWith('"')) -or ($v.StartsWith("'") -and $v.EndsWith("'"))) {
            return $v.Substring(1, $v.Length - 2)
        }
    }
    if ($v -eq 'true') { return $true }
    if ($v -eq 'false') { return $false }
    return $v
}

function script:Parse-YamlInlineList {
    param([string]$Raw)
    $v = (script:Strip-YamlInlineComment $Raw).Trim()
    if (-not ($v.StartsWith('[') -and $v.EndsWith(']'))) {
        return @()
    }
    $inner = $v.Substring(1, $v.Length - 2).Trim()
    if ([string]::IsNullOrWhiteSpace($inner)) {
        return @()
    }
    $items = New-Object System.Collections.Generic.List[string]
    foreach ($part in ($inner -split ',')) {
        $item = (script:Parse-YamlScalar $part)
        if ($null -ne $item -and "$item" -ne '') {
            $items.Add("$item")
        }
    }
    return $items.ToArray()
}

function script:Get-WorkspaceProjects {
    $hubRoot = script:Resolve-HubRoot
    $wsRoot = script:Resolve-WorkspaceRoot
    $regPath = Join-Path $hubRoot 'registry\projects.yaml'
    if (-not (Test-Path -LiteralPath $regPath)) {
        throw "未找到项目登记表：$regPath"
    }

    $lines = Get-Content -LiteralPath $regPath -Encoding UTF8
    $rawProjects = New-Object System.Collections.Generic.List[hashtable]
    $inProjects = $false
    $current = $null

    foreach ($line in $lines) {
        $trimmed = $line.Trim()
        if ($trimmed -eq '' -or $trimmed.StartsWith('#')) {
            continue
        }
        if ($line -match '^projects:\s*$') {
            $inProjects = $true
            continue
        }
        if (-not $line.StartsWith(' ') -and $inProjects) {
            $inProjects = $false
            continue
        }
        if (-not $inProjects) {
            continue
        }
        if ($line -match '^\s{2}-\s+([A-Za-z0-9_]+):\s*(.*)$') {
            if ($null -ne $current) {
                $rawProjects.Add($current)
            }
            $current = [ordered]@{
                id        = ''
                name      = ''
                path      = ''
                domain    = ''
                sync      = ''
                zone      = ''
                full_path = ''
                rel_ws    = $null
                aliases   = @()
                notes     = ''
                planned   = $false
            }
            $k = $Matches[1]
            $valRaw = $Matches[2]
            if ($k -eq 'aliases') {
                $current[$k] = script:Parse-YamlInlineList $valRaw
            } else {
                $current[$k] = script:Parse-YamlScalar $valRaw
            }
            continue
        }
        if ($null -ne $current -and $line -match '^\s{4}([A-Za-z0-9_]+):\s*(.*)$') {
            $k = $Matches[1]
            $valRaw = $Matches[2]
            if ($k -eq 'aliases') {
                $current[$k] = script:Parse-YamlInlineList $valRaw
            } else {
                $current[$k] = script:Parse-YamlScalar $valRaw
            }
        }
    }
    if ($null -ne $current) {
        $rawProjects.Add($current)
    }

    $hubDeclaredRel = ''
    foreach ($rp in $rawProjects) {
        if ("$($rp['id'])".Trim().ToLowerInvariant() -eq 'workspace_hub') {
            $hubDeclaredRel = ("$($rp['path'])" -replace '\\', '/').Trim('/')
            break
        }
    }

    $zoneMaps = script:Get-PlacementZoneMaps -HubRoot $hubRoot
    $projects = New-Object System.Collections.Generic.List[psobject]
    foreach ($rp in $rawProjects) {
        $obj = [pscustomobject]$rp
        $full = script:Resolve-ProjectPath -Project $obj -WorkspaceRoot $wsRoot -HubRoot $hubRoot -HubDeclaredRel $hubDeclaredRel
        $relWs = script:Get-RelUnderWorkspace -FullPath $full -WorkspaceRoot $wsRoot
        $obj.full_path = $full
        $obj.rel_ws = $relWs
        $obj.zone = script:Get-ZoneFromPath -RelPath $relWs -DirToKey $zoneMaps.DirToKey
        $projects.Add($obj)
    }
    return $projects.ToArray()
}

function global:goto {
    [CmdletBinding()]
    param(
        [Parameter(Position = 0)]
        [string]$Target,

        [Alias('l')]
        [switch]$List,

        [Alias('a')]
        [switch]$All,

        [ValidateSet('', 'hub', 'queue', 'active')]
        [string]$Domain = '',

        [string]$Zone = '',

        [Alias('p')]
        [switch]$PrintPath
    )

    $projects = script:Get-WorkspaceProjects

    if ($List -or [string]::IsNullOrWhiteSpace($Target)) {
        $zoneFilter = $Zone.Trim().ToLowerInvariant()
        $rows = foreach ($p in $projects) {
            $full = $p.full_path
            $exists = Test-Path -LiteralPath $full
            if (-not $All -and (-not $exists)) { continue }
            if (-not [string]::IsNullOrWhiteSpace($Domain) -and $p.domain -ne $Domain) { continue }
            if (-not [string]::IsNullOrWhiteSpace($zoneFilter) -and $p.zone.ToLowerInvariant() -ne $zoneFilter) { continue }
            [pscustomobject]@{
                ID      = $p.id
                Domain  = $p.domain
                Zone    = $p.zone
                Sync    = $p.sync
                Exists  = if ($exists) { 'Y' } elseif ($p.planned) { 'plan' } else { '-' }
                Aliases = ($p.aliases -join ', ')
                Path    = if ($null -ne $p.rel_ws -and $p.rel_ws -ne '') { $p.rel_ws } else { $full }
            }
        }
        $rows | Format-Table -AutoSize
        return
    }

    $needle = $Target.Trim().ToLowerInvariant()

    # 1. Exact ID match
    $matched = @($projects | Where-Object { $_.id.ToLowerInvariant() -eq $needle })

    # 2. Exact alias match
    if ($matched.Count -eq 0) {
        $matched = @($projects | Where-Object {
            ($_.aliases | ForEach-Object { $_.ToLowerInvariant() }) -contains $needle
        })
    }

    # 3. Substring fallback on id / aliases / name
    if ($matched.Count -eq 0) {
        $matched = @($projects | Where-Object {
            $_.id.ToLowerInvariant().Contains($needle) -or
            $_.name.ToLowerInvariant().Contains($needle) -or
            (($_.aliases | Where-Object { $_.ToLowerInvariant().Contains($needle) }).Count -gt 0)
        })
    }

    if ($matched.Count -eq 0) {
        Write-Warning "未在 registry/projects.yaml 中找到匹配 '$Target' 的项目。运行 'goto -List -All' 查看全部条目。"
        return
    }

    if ($matched.Count -gt 1) {
        Write-Warning "匹配到多个候选项目，请使用更精确的 id 或别名："
        $matched | Select-Object id, domain, zone, @{n='aliases';e={$_.aliases -join ', '}}, path | Format-Table -AutoSize
        return
    }

    $item = $matched[0]
    $fullPath = $item.full_path

    if ($PrintPath) {
        Write-Output $fullPath
        return
    }

    if (-not (Test-Path -LiteralPath $fullPath)) {
        $tag = if ($item.planned) { 'planned: 尚未落盘' } else { '本机未拉取' }
        Write-Warning "目标目录在本机不存在：$fullPath（$tag | domain=$($item.domain) | sync=$($item.sync)）"
        return
    }

    Set-Location -LiteralPath $fullPath
    Write-Host ("-> {0} ({1} | {2} | {3} | {4})" -f $fullPath, $item.id, $item.domain, $item.zone, $item.sync) -ForegroundColor Cyan
}

# Register Tab completion for `goto <id|alias>` and `goto -Zone <zone>`
if (Get-Command Register-ArgumentCompleter -ErrorAction SilentlyContinue) {
    Register-ArgumentCompleter -CommandName 'goto' -ParameterName 'Target' -ScriptBlock {
        param($commandName, $parameterName, $wordToComplete, $commandAst, $fakeBoundParameters)
        try {
            $items = script:Get-WorkspaceProjects
            $candidates = New-Object System.Collections.Generic.List[System.Management.Automation.CompletionResult]
            foreach ($p in $items) {
                $keys = @($p.id) + @($p.aliases)
                foreach ($k in $keys) {
                    if ([string]::IsNullOrWhiteSpace($k)) { continue }
                    if ($k.StartsWith($wordToComplete, [System.StringComparison]::OrdinalIgnoreCase)) {
                        $tip = "$($p.name) [$($p.domain)/$($p.zone) | $($p.path)]"
                        $candidates.Add([System.Management.Automation.CompletionResult]::new($k, $k, 'ParameterValue', $tip))
                    }
                }
            }
            $candidates
        } catch {
            @()
        }
    }

    Register-ArgumentCompleter -CommandName 'goto' -ParameterName 'Zone' -ScriptBlock {
        param($commandName, $parameterName, $wordToComplete, $commandAst, $fakeBoundParameters)
        try {
            $hubRoot = script:Resolve-HubRoot
            $maps = script:Get-PlacementZoneMaps -HubRoot $hubRoot
            $allZones = @($maps.ZoneKeys) + @('other')
            $candidates = New-Object System.Collections.Generic.List[System.Management.Automation.CompletionResult]
            foreach ($zk in $allZones) {
                if ([string]::IsNullOrWhiteSpace($zk)) { continue }
                if ($zk.StartsWith($wordToComplete, [System.StringComparison]::OrdinalIgnoreCase)) {
                    $candidates.Add([System.Management.Automation.CompletionResult]::new($zk, $zk, 'ParameterValue', "Zone: $zk"))
                }
            }
            $candidates
        } catch {
            @()
        }
    }
}

# If executed directly (not dot-sourced), invoke goto immediately with passed args
if ($MyInvocation.InvocationName -ne '.') {
    goto @PSBoundParameters
}
