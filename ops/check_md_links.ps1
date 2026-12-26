# check_md_links.ps1 — workspace_hub 仓内 Markdown 断链自检脚本（纯只读）
# 用法：
#   pwsh -File ops/check_md_links.ps1                     # 扫描全仓（含 infra/playbooks/）
#   pwsh -File ops/check_md_links.ps1 -ExcludePlaybooks   # 仅扫描现役文档，跳过 infra/playbooks/

[CmdletBinding()]
param(
    [string]$Root = (Split-Path -Parent $PSScriptRoot),
    [switch]$ExcludePlaybooks
)

$Root = (Resolve-Path -LiteralPath $Root).Path.TrimEnd('\')
$broken = New-Object System.Collections.Generic.List[string]
$warnExt = New-Object System.Collections.Generic.List[string]

$files = Get-ChildItem -LiteralPath $Root -Recurse -File -Filter '*.md' | Where-Object {
    if ($_.FullName -match '\\(\.git|node_modules|dist)\\') { return $false }
    if ($ExcludePlaybooks -and $_.FullName -match '\\infra\\playbooks\\') { return $false }
    return $true
}

foreach ($f in $files) {
    $rawText = Get-Content -LiteralPath $f.FullName -Raw -Encoding UTF8
    # 移除围栏代码块与行内反引号代码，避免模板/示例代码中的占位链接误报
    $cleanText = [regex]::Replace($rawText, '(?ms)^```.*?^```', '')
    $cleanText = [regex]::Replace($cleanText, '`[^`\r\n]+`', '')
    foreach ($m in [regex]::Matches($cleanText, '\]\(([^)#\s]+)(?:#[^)\s]*)?\)')) {
        $target = [uri]::UnescapeDataString($m.Groups[1].Value.Trim())
        if ($target -match '^(?i)(https?://|mailto:|customization://|ui://|orca://|#)') { continue }
        $isFileUri = $target -like 'file:///*'
        $resolved = if ($isFileUri) { $target.Substring(8) } else { Join-Path $f.DirectoryName $target }
        if (-not (Test-Path -LiteralPath $resolved)) {
            $rel = $f.FullName.Substring($Root.Length + 1)
            if ($isFileUri) {
                $warnExt.Add("$rel  ->  $target")
            } else {
                $broken.Add("$rel  ->  $target")
            }
        }
    }
}

if ($broken.Count -eq 0 -and $warnExt.Count -eq 0) {
    Write-Host ("OK: 已扫描 {0} 份 Markdown，0 断链。" -f $files.Count) -ForegroundColor Green
    exit 0
}
if ($broken.Count -gt 0) {
    Write-Host ("BROKEN ({0} 处仓内相对断链):" -f $broken.Count) -ForegroundColor Red
    $broken | ForEach-Object { Write-Host "  $_" -ForegroundColor Red }
}
if ($warnExt.Count -gt 0) {
    Write-Host ("WARN-EXTERNAL ({0} 处仓外 file:/// 路径本机不存在):" -f $warnExt.Count) -ForegroundColor Yellow
    $warnExt | ForEach-Object { Write-Host "  $_" -ForegroundColor Yellow }
}
if ($broken.Count -gt 0) { exit 1 } else { exit 0 }
