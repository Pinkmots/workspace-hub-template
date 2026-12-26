# 通用开发环境、PowerShell 7 配置与软件落位指南（`dev_and_software.md`）

> **定位**：多端通用的工作区初始化骨架、PowerShell 7 编码与环境配置、Python (`uv`) 管理、多 AI Agent 解耦，以及常见桌面软件/外部资产的推荐落位方法。  
> **配套阅读**：[workspace_layout.md](./workspace_layout.md) · [git_and_agents.md](./git_and_agents.md) · [infra/README.md](../README.md)

---

## 一、主工作区极简骨架初始化（按 `placement.json` 动态建区 · 零空壳）

新机部署时仅初始化一级分区目录，二级及以下目录随真实项目按需创建，绝不预建空壳。以下脚本直接读取 [registry/placement.json](../../registry/placement.json) 的 `zones[].dir`（默认开箱为 6 大区预设；若你已自定义分区，自动按你的自定义目录名创建）：

```powershell
$WorkspaceRoot = if ($env:WORKSPACE_ROOT) { $env:WORKSPACE_ROOT } else { "D:\Workspace" }
$PlacementPath = Join-Path (Split-Path -Parent (Split-Path -Parent $PWD)) "registry\placement.json"
# 在 workspace_hub 根目录运行时直接读 .\registry\placement.json
if (Test-Path ".\registry\placement.json") { $PlacementPath = ".\registry\placement.json" }

$Zones = (Get-Content $PlacementPath -Raw -Encoding UTF8 | ConvertFrom-Json).zones | ForEach-Object { $_.dir }
foreach ($d in $Zones) {
    New-Item -ItemType Directory -Path (Join-Path $WorkspaceRoot $d) -Force | Out-Null
}
Write-Host ("主工作区一级骨架初始化完成 ({0} 个分区): {1}" -f $Zones.Count, $WorkspaceRoot) -ForegroundColor Green
```

---

## 二、配置 PowerShell 7（UTF-8 防乱码 + `uv` 环境快捷函数）

### 2.1 安装基础 CLI 工具
```powershell
winget install -e --id Microsoft.PowerShell
winget install -e --id astral-sh.uv
pwsh --version; uv --version; git --version
```

### 2.2 幂等写入 PowerShell 7 / 5.1 统一 Profile（不覆盖 `goto` 挂载块）
Windows 终端中文输出偶发乱码，推荐在 PowerShell 7 与 Windows PowerShell 5.1 的 `$PROFILE` 中统一锁定 UTF-8，并可选挂载 `uls` / `uact` 两个轻量 `uv` 环境快捷命令（以下脚本采用标记块幂等更新，不会覆盖 `ops/deploy.ps1` 写入的 `goto` 挂载块）：

```powershell
$StartMark = '# >>> ai-env-utf8-and-uv >>>'
$EndMark   = '# <<< ai-env-utf8-and-uv <<<'
$Block = @'
# >>> ai-env-utf8-and-uv >>>
[Console]::InputEncoding  = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding           = [System.Text.UTF8Encoding]::new($false)

function uls {
    if (-not (Test-Path "C:\uv_envs")) { Write-Host "C:\uv_envs 尚未创建"; return }
    Get-ChildItem "C:\uv_envs" -Directory | ForEach-Object {
        $py = Join-Path $_.FullName "Scripts\python.exe"
        $ver = if (Test-Path $py) { (& $py --version 2>&1) -join '' } else { '(missing python)' }
        [PSCustomObject]@{ Env = $_.Name; Python = $ver; Path = $_.FullName }
    } | Format-Table -AutoSize
}

function uact {
    param([Parameter(Mandatory)][string]$Name)
    $act = "C:\uv_envs\$Name\Scripts\Activate.ps1"
    if (Test-Path $act) { & $act } else { Write-Host "未找到环境: $act" -ForegroundColor Red }
}
# <<< ai-env-utf8-and-uv <<<
'@

$docsDir = [Environment]::GetFolderPath('MyDocuments')
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
foreach ($prof in @(
    (Join-Path $docsDir 'PowerShell\Microsoft.PowerShell_profile.ps1'),
    (Join-Path $docsDir 'WindowsPowerShell\Microsoft.PowerShell_profile.ps1')
)) {
    New-Item -ItemType Directory -Path (Split-Path $prof) -Force | Out-Null
    if (Test-Path -LiteralPath $prof) {
        $content = Get-Content -LiteralPath $prof -Raw -Encoding UTF8
        $pat = [regex]::Escape($StartMark) + '[\s\S]*?' + [regex]::Escape($EndMark)
        if ([regex]::IsMatch($content, $pat)) {
            $newContent = [regex]::Replace($content, $pat, $Block)
        } else {
            $sep = if ($content.EndsWith("`n")) { "`r`n" } else { "`r`n`r`n" }
            $newContent = $content + $sep + $Block + "`r`n"
        }
    } else {
        $newContent = $Block + "`r`n"
    }
    [System.IO.File]::WriteAllText($prof, $newContent, $utf8NoBom)
}
New-Item -ItemType Directory -Path "C:\uv_envs" -Force | Out-Null
```

---

## 三、环境变量、`uv` 虚拟环境与缓存分流铁律

### 3.1 禁止代码硬编码盘符
代码一律通过环境变量（如 `WORKSPACE_ROOT`、`DATA_EXPORT_DIR`）或相对路径定位目录：

```powershell
[Environment]::SetEnvironmentVariable("WORKSPACE_ROOT", "D:\Workspace", "User")
[Environment]::SetEnvironmentVariable("PYTHONUTF8", "1", "User")
```

### 3.2 `UV_CACHE_DIR` 同盘硬链接与大模型权重禁区（铁律）

| 变量 / 目录 | 通用规则 | 底层原因 |
|---|---|---|
| **`UV_CACHE_DIR`** | **保持与虚拟环境同一 NTFS 分区**（日常环境在 `C:\uv_envs\` 时，严禁把全局 `UV_CACHE_DIR` 改到 D 盘，保留默认 `%LOCALAPPDATA%\uv\cache`）；仅当在数据盘单独创建重型 `.venv` 时，在**当前终端临时覆盖** `$env:UV_CACHE_DIR="<同盘缓存目录>"` | `uv` 只有缓存与虚拟环境位于同一分区时才能触发零复制 NTFS 硬链接；跨盘全局设置会退化成全量拷贝，导致磁盘占用暴涨 |
| **`HF_HOME` / `MODELSCOPE_CACHE` / `TORCH_HOME`** | 统一指向工作区外的数据盘缓存目录（如 `<App_Data>\_cache\` 或专用模型盘目录），**严禁放入 `WORKSPACE_ROOT` 内** | 避免几十 GB 模型权重污染工作区备份、Git 扫描或撑爆系统盘 |

### 3.3 Python (`uv`) 推荐分层用法
1. **托管 Python 母本**：`uv python install 3.12`（默认托管在 `%APPDATA%\uv\python\`，创建环境建议加 `--python-preference only-managed`）；
2. **全局常用命名环境**：放在 `C:\uv_envs\<env_name>\`（配合上文 `uls` / `uact` 快速切换），或独立工程在项目目录内用 `uv init` + `pyproject.toml` + `uv.lock` 管理 `.venv`；
3. **独立全局 CLI 工具**：用 `uv tool install ruff` 等隔离安装，不污染业务环境。

```powershell
# 创建命名虚拟环境（加 --seed 内置原生 pip）
uv venv C:\uv_envs\myenv --python 3.12 --python-preference only-managed --seed

# 导出与复现依赖
uv pip freeze --python C:\uv_envs\myenv\Scripts\python.exe > requirements.txt
uv pip install --python C:\uv_envs\myenv\Scripts\python.exe -r requirements.txt
```

---

## 四、多 AI Agent 四层解耦与插件路径实测结论

多客户端（Antigravity / Claude Code / Codex / DSH / Orca / Gemini CLI 等）并存时，推荐四层解耦：

| 层级 | 放置位置 | 日常与换机策略 |
|---|---|---|
| **① 客户端 / CLI 本体与实时运行配置** | 系统盘默认路径（程序目录与 `%USERPROFILE%\.<tool>\`） | 不硬改本体路径，重装即复原 |
| **② 高价值轻配置与跨项目 AI 资产** | 通用 Prompt / Skills / 模板归控制面区（默认 `40_Env\ai_assets\`）；脱敏配置备份归 `40_Env\configs\` | 纳入同步，**严禁明文 API Key / Token** |
| **③ 临时赛马 / 并行分支 / 重型拆包** | 非 Git 赛马入临时区（默认 `00_Inbox\arena\`）；个人 Git 并行入开发区 `_worktrees\`（默认 `20_Dev\_worktrees\`）；重型拆包入 `<App_Data>\_scratch\` | 严禁按 AI 品牌建正式业务目录 |
| **④ 历史对话缓存与大体积日志** | 默认位置（不手动搬迁） | 不纳入常规同步；换机前按官方或本地离线方式完整备份 |

**实测路径避坑**：
- **Antigravity（AGY）**：全局插件位于 `%USERPROFILE%\.gemini\config\plugins\` 且**必须为实体目录**（AGY 会跳过 `plugins/` 下的 NTFS Junction，`ops/deploy.ps1` 已自动以实体目录同步）；
- **共享 Agents / DSH / Orca / Codex**：共享技能目录位于 `%USERPROFILE%\.agents\skills\`（支持 NTFS Junction 指向单一源）。

---

## 五、常见软件与外部资产的推荐落位方法

### 5.1 四条落位原则
1. **无状态系统盘**：常规桌面软件、IDE 与 CLI（优先用 `winget` / `uv` / `npm` 安装）一律装系统盘默认路径。
2. **工作区纯净**：`WORKSPACE_ROOT` 只放需要编辑、版本管理或沉淀的项目与知识；不放成品软件本体、安装包、聊天记录缓存或拆包碎片。
3. **`<App_Data>\` 承接非工作区重资产**（通常为数据盘根下 `D:\App_Data\`）：统一收口绿色便携工具、重数据软件的数据目录、重缓存与临时拆包沙盒。
4. **装完即删 + 移动前释放句柄**：普通安装包装完即删；移动 Git 仓前先关闭 SourceGit / IDE / Agent 释放文件句柄。

### 5.2 按软件类型的推荐处理方式（方法论速查）

| 类别 | 常见代表 | 推荐处理方式（本体 vs 数据/缓存） |
|---|---|---|
| **① 常规桌面软件 / IDE / CLI** | VS Code、AGY、DSH、Orca、Obsidian、DBeaver、Git、`gh`、`uv`、Node.js | 本体走系统盘默认路径（优先 `winget`）；轻配置留 `%APPDATA%` / `%USERPROFILE%`；脱敏配置模板按需备入控制面区（默认 `40_Env\configs\`） |
| **② 绿色免安装 / 便携工具 & 单文件 CLI** | SourceGit 便携版、`ffmpeg`、`rclone`、`7za` 等 | 绿色目录统一放 `<App_Data>\Portable_Tools\<软件名>\`；**单文件 CLI 统一放 `<App_Data>\Portable_Tools\_bin\`** 并一次加入用户 `PATH` 全局生效 |
| **③ 重数据即时通讯 / 办公 / 网盘与本地模型** | 微信、企业微信、飞书、QQ、网盘客户端、Ollama / 本地模型 | **本体照常装系统盘**；在客户端「设置 → 文件管理 / 存储路径」中将数据目录迁至 `<App_Data>\<软件名>\`（**切勿直接手动挪动或删除 `AppData` 内部目录**）；大模型权重用环境变量指到 `<App_Data>\_cache\` 远离 `WORKSPACE_ROOT` |
| **④ 宿主插件 / 主题 / Skills** | VS Code / 浏览器扩展、AGY / DSH / Obsidian 插件 | 纯商店安装走宿主默认；需自行源码改写或二次开发的插件源码放开发区（默认 `20_Dev\agent_plugins\`） |
| **⑤ 自研 / 二次开发 / 需编译源码仓** | 工具库、CLI 应用、开源项目 Fork | `git clone` 进开发区（默认 `20_Dev\{toolkits,agent_plugins,apps_tools}\`）；大体积媒体/编译产物用 `.gitignore` 与 `_local_assets\` 隔离 |
| **⑥ 一次性试用 / 拆包 / 安装包** | 试跑原型、临时拆包、`.exe` / `.msi` 安装包 | 代码试跑入临时区（默认 `00_Inbox\YYYYMM_主题\`，月底清理或晋升）；重型拆包入 `<App_Data>\_scratch\`；普通安装包装完即删 |

---

## 六、通用系统盘空间瘦身推荐方法（低风险）

1. **清理系统临时文件**：定期运行 `cleanmgr`（清理 Windows 更新与临时文件）或清理 `$env:LOCALAPPDATA\Temp`。
2. **清理常见包管理器缓存**：
   ```powershell
   uv cache clean
   pip cache purge
   npm cache clean --force
   pnpm store prune
   ```
3. **盘查 `%USERPROFILE%\.cache` 占用大户**（先看清再删，不盲目全清）：
   ```powershell
   Get-ChildItem "$env:USERPROFILE\.cache" -Directory -Force | ForEach-Object {
       $bytes = (Get-ChildItem $_.FullName -Recurse -Force -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum
       [PSCustomObject]@{ SizeMB = [math]::Round($bytes / 1MB, 1); Name = $_.Name; Path = $_.FullName }
   } | Sort-Object SizeMB -Descending | Format-Table -AutoSize
   ```
4. **聊天与办公软件缓存**：统一在微信 / 飞书 / 企微 / QQ / WPS 客户端设置内点击「清理缓存」或迁移文件存储目录，**严禁直接删除 `AppData` 下对应软件目录**。
5. **按需关闭休眠文件**（台式机或不需要休眠时可释放约 8~16 GB）：管理员终端执行 `powercfg /h off`（恢复用 `powercfg /h on`）。

---

## 七、换机 / 重装前的通用轻量容灾方法论

遵循「无状态系统盘 + 仓外隔离」后，换机或重装系统只需保护三类资产，无需做冗重的整盘手工搬家：

1. **导出已装软件清单与只读环境变量对照**（不直接导回旧环境变量，防把旧盘符污染到新机）：
   ```powershell
   $Out = "<你的离线备份盘>\OS_Snapshot_$(Get-Date -Format yyyyMMdd)"
   New-Item -ItemType Directory -Path $Out -Force | Out-Null
   winget export -o "$Out\winget_apps.json" --accept-source-agreements
   [Environment]::GetEnvironmentVariables("User") | Out-File "$Out\env_user.txt" -Encoding UTF8
   ```
2. **工作区轻量容灾镜像（剔除大文件、依赖缓存与构建产物）**：
   ```powershell
   # 仅镜像 <= 50 MB 的代码、文档与配置，自动跳过重缓存与大底表
   robocopy "$env:WORKSPACE_ROOT" "<你的离线备份盘>\Workspace_Mirror" /E `
       /XD data data_exports _local_assets _worktrees release node_modules __pycache__ .venv envs `
       /XF *.csv *.parquet *.pkl *.exe /MAX:52428800 /R:1 /W:1
   ```
3. **本机私有配置与 AI 客户端凭据（严禁上传公网盘）**：
   - `~/.config/workspace-hub/local.json` 与 `~/.config/git/local_patterns.json`；
   - AI 客户端本地目录（如 `~/.gemini/`、`~/.dsh/`）含本地 OAuth/API 凭据与历史对话，备份前须**先从系统托盘彻底退出客户端**，仅存离线加密盘，严禁上传公网盘；
   - 新机装完 Git / `pwsh` / `py`（如需 `git_guard` 再装 `gitleaks`）后，拉下自己的私有 `workspace_hub` 跑一次 `pwsh -File ops/deploy.ps1 -MachineId <本机短名>`（按需附加 `-EnableGitGuard` / `-EnablePlugin`）即可秒级恢复全部导航、跳转与可选安全护栏。
