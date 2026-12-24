# 通用开发、软件环境与外部资产落位规范（`dev_and_software.md`）

> **定位**：多端通用的工作区初始化脚本、Python (`uv`) / R 编程环境、系统盘瘦身、多 Agent 四层解耦与 6 类软件/外部资产落位指南。  
> **配套阅读**：[workspace_layout.md](./workspace_layout.md) · [git_and_agents.md](./git_and_agents.md) · [playbooks/README.md](../playbooks/README.md)

---

## 一、主工作区极简骨架初始化（零空壳）

新机部署时仅初始化 6 个一级目录，二级及以下目录随真实项目按需创建，绝不预建空壳：

```powershell
$WorkspaceRoot = if ($env:WORKSPACE_ROOT) { $env:WORKSPACE_ROOT } else { "D:\Workspace" }
foreach ($d in @("00_Inbox", "10_Work", "20_Dev", "30_Knowledge", "40_Env", "90_Archive")) {
    New-Item -ItemType Directory -Path (Join-Path $WorkspaceRoot $d) -Force | Out-Null
}
Write-Host "主工作区 6 大一级骨架初始化完成: $WorkspaceRoot" -ForegroundColor Green
```

---

## 二、环境变量与缓存分流铁律

### 2.1 禁止代码硬编码盘符
代码一律通过 `WORKSPACE_ROOT` / `DATA_EXPORT_DIR` 环境变量或相对路径定位目录：

```powershell
[Environment]::SetEnvironmentVariable("WORKSPACE_ROOT", "D:\Workspace", "User")
# 按需配置公共数据导出池环境变量（不绑定具体目录结构）
# [Environment]::SetEnvironmentVariable("DATA_EXPORT_DIR", "<数据导出目录>", "User")
```

### 2.2 `UV_CACHE_DIR` 同盘硬链接与大模型权重禁区（铁律）

| 变量 / 目录 | 通用规则 | 底层原因 |
|---|---|---|
| **`UV_CACHE_DIR`** | **保持与虚拟环境同一 NTFS 分区**（日常环境在 `C:\uv_envs\` 时，严禁把全局 `UV_CACHE_DIR` 改到 D 盘，保留默认 `%LOCALAPPDATA%\uv\cache`）；仅当在数据盘单独创建重型 `.venv` 时，在**当前终端临时覆盖** `$env:UV_CACHE_DIR="<同盘缓存目录>"` | `uv` 只有缓存与虚拟环境位于同一分区时才能触发零复制 NTFS 硬链接；跨盘全局设置会退化成全量拷贝，导致磁盘占用暴涨 |
| **`HF_HOME` / `MODELSCOPE_CACHE` / `TORCH_HOME`** | 统一指向工作区外的数据盘缓存目录（如 `<App_Data>\_cache\` 或专用模型盘目录），**严禁放入 `WORKSPACE_ROOT` 内** | 避免几十 GB 模型权重污染工作区备份、Git 扫描或撑爆系统盘 |

---

## 三、Python (`uv`) 与 R / Rtools 标准配置

### 3.1 Python：`uv` + `C:\uv_envs\`（三层结构）
1. **官方安装包母本**（按需安装，`PrependPath=0`）：`%LOCALAPPDATA%\Programs\Python\Python3xx\`
2. **`uv` 托管母本**：`%APPDATA%\uv\python\`（创建环境建议加 `--python-preference only-managed`）
3. **日常命名虚拟环境**：`C:\uv_envs\<env_name>\`（加 `--seed` 内置原生 `pip`）；独立工程也可在项目目录内用 `uv init` + `pyproject.toml` + `uv.lock` 维护 `.venv`。

```powershell
# 创建命名虚拟环境
uv python list --only-installed
uv venv C:\uv_envs\myenv --python 3.12 --python-preference only-managed --seed

# 导出与复现
uv pip freeze --python C:\uv_envs\myenv\Scripts\python.exe > requirements.txt
uv pip install --python C:\uv_envs\myenv\Scripts\python.exe -r requirements.txt

# 独立全局 CLI 沙箱（不污染任何业务环境）
uv tool install ruff
uv tool list
uv tool upgrade --all
```

**`uv` 能力边界备忘**：
- **非 Python 系统二进制/驱动**（CUDA Toolkit、Graphviz、FFmpeg 等）：走 `winget` 或官方安装包，与 `uv` 互不干扰；
- **无 Windows `.whl` 的冷门 C/C++ 源码包**：优先 `--only-binary :all:` 或换版本；确需本地编译再装 Visual Studio Build Tools（C++ 桌面开发）；
- **重度依赖 Conda-forge 非 Python 系统库的项目（如 GIS / 生信）**：在对应项目目录内使用轻量 **`pixi`** 单独管理，无需装回完整 Anaconda。

### 3.2 R / Rtools / RStudio 标准配置
- **本体与工具链**：装系统盘标准路径（如 `C:\Program Files\R\R-4.5.x`、`C:\rtools45` 并设 `RTOOLS45_HOME`，将 `R\bin` 加入 `Path`）。
- **用户包库分离**：第三方包统一装在用户库 `%LOCALAPPDATA%\R\win-library\<major.minor>`，日常 `install.packages()` 免管理员权限且小版本升级无需搬包。
- **PowerShell 避坑**：PowerShell 中单字母 `R` 是内置 `Invoke-History` 别名，命令行须始终使用 **`Rscript`** 或 **`R.exe`**。
- **与 `uv` 联动**：在 R 中可通过 `reticulate::use_virtualenv("C:/uv_envs/<env>", required = TRUE)` 复用既有 Python 环境。

---

## 四、多 AI Agent 四层解耦与插件路径实测结论

针对 Antigravity（AGY）、Claude Code、Codex、DeepSeek Harness（DSH）、Orca、Gemini CLI 等多工具并存，采用四层解耦：

| 层级 | 放置位置 | 日常与重装策略 |
|---|---|---|
| **① 客户端 / CLI 本体与实时运行配置** | 系统盘默认路径（程序目录与 `%USERPROFILE%\.<tool>\`） | 不硬改路径，重装即复原 |
| **② 高价值轻配置与跨项目 AI 资产** | 通用 Prompt / Skills / 模板归 `WORKSPACE_ROOT\40_Env\ai_assets\`；脱敏配置备份归 `40_Env\configs\agents\` | 重装必保，**严禁明文 API Key / Token** |
| **③ 临时赛马 / 并行分支 / 重型拆包** | 非 Git 赛马入 `00_Inbox\arena\`；个人 Git 并行入 `20_Dev\_worktrees\`；重型拆包入 `<App_Data>\_scratch\` | 严禁按 AI 品牌建正式业务目录 |
| **④ 历史对话缓存与大体积日志** | 默认位置（不手动搬迁） | 不纳入常规同步；重装灾备按 [playbooks/README.md](../playbooks/README.md) 处理 |

**实测关键路径约束（防踩坑）**：
- **Antigravity（AGY）**：全局插件/技能位于 `%USERPROFILE%\.gemini\config\plugins\`，且**必须为实体目录**——AGY 语言服务器不扫描 `~/.agents/skills/`，且 `GetAllPlugins` 会跳过 `plugins/` 下的 NTFS Junction。
- **DSH / Orca / Codex**：共享技能目录位于 `%USERPROFILE%\.agents\skills\`；DSH 自身技能位于 `%USERPROFILE%\.dsh\skills\`（支持 Junction 指向单一源）。

---

## 五、6 类软件与外部资产落位规范

### 5.1 四条落位铁律
1. **无状态系统盘**：常规桌面软件、IDE 与 CLI（`winget` / `uv` / `npm` / R）装系统盘默认路径。
2. **工作区纯净**：`WORKSPACE_ROOT` 只放需编辑、版本管理或沉淀的项目与知识；严禁放成品软件本体、安装包、聊天记录缓存或拆包碎片。
3. **`<App_Data>\` 承接非工作区重资产**（通常为数据盘根下 `D:\App_Data\`）：统一收口绿色便携工具、重数据软件存储目录、模型/工具重缓存与一次性拆包沙盒。
4. **装完即删 + 移动前释放句柄**：安装包验证后顺手删除；移动 Git 仓或项目前先关闭 SourceGit / IDE / Agent 释放文件句柄。

### 5.2 6 类分类速查与 10 秒决策树

| 类别 | 典型代表 | 本体 / 源码落位 | 数据 / 配置 / 缓存 |
|---|---|---|---|
| **① 常规桌面软件 / IDE / CLI** | VS Code、AGY、DSH、Orca、Obsidian、DBeaver、Git、`gh`、`uv`、R | 系统盘默认路径（优先 `winget`） | 轻配置留 `%APPDATA%` / `%USERPROFILE%\.<tool>`；脱敏模板可备 `40_Env\configs\` |
| **② 绿色免安装 / 便携工具 & 单文件 CLI** | SourceGit 便携版、`ffmpeg`、`rclone`、`7za`、单文件工具 | `<App_Data>\Portable_Tools\<软件名>\`；**单文件 CLI 统一入 `<App_Data>\Portable_Tools\_bin\`**（一次加入用户 `PATH` 全局生效） | 产出的项目文件放 `WORKSPACE_ROOT` 对应区，与软件本体解耦 |
| **③ 重数据 / 重缓存客户端与本地运行时** | 微信、飞书、企微、QQ、网盘、Ollama / 本地权重、Docker 镜像 | 软件本体装系统盘默认路径 | 客户端设置内将数据目录改至 `<App_Data>\<软件名>\`；模型缓存指 `<App_Data>\_cache\`（严禁入 `WORKSPACE_ROOT`；网盘同步目录严禁纳入自动去重清理） |
| **④ 宿主生态插件 / 主题 / Skills / MCP** | VS Code/浏览器扩展、AGY 主题与汉化、DSH/Obsidian 插件 | 纯商店安装走宿主默认；需本地源码改写/打补丁放 `20_Dev\agent_plugins\`（Obsidian 插件层放 `30_Knowledge\obsidian\_plugins\`） | 运行态留宿主目录，视为可重建态 |
| **⑤ 自研 / 二次开发 / 需编译源码仓** | 自研工具库、插件源码、需提 PR 或编译的开源项目 | `git clone` 进 `20_Dev\{toolkits,agent_plugins,apps_tools}\` | 编译产物与大素材用 `.gitignore` + `_local_assets\` 隔离 |
| **⑥ 一次性试用 / 重型拆包 / 安装包** | 试跑开源项目、asar 拆包、`.exe`/`.msi` 安装包 | 代码试跑入 `00_Inbox\YYYYMM_主题\`；重型拆包入 `<App_Data>\_scratch\`；普通安装包装完即删（稀缺离线驱动可留 `<App_Data>\Installers_Keep\`） | 确认长期保留再只移不拷晋升正式区，否则用完即清 |

**`<App_Data>\` 按需子目录约定（零空壳）**：`Portable_Tools\`（含 `_bin\`）、`<重数据软件名>\`、`_cache\`、`_scratch\`（含工作仓 Worktree 隔离目录 `_scratch\worktrees_work\`）、`Installers_Keep\`（可选）。

---

## 六、通用系统盘空间瘦身 SOP（低风险）

1. **清理用户临时目录与系统更新缓存**：
   ```powershell
   Get-ChildItem "$env:LOCALAPPDATA\Temp" -Force | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
   # Win + R 运行 cleanmgr -> 选系统盘 -> 清理系统文件（Windows 更新清理 / 传递优化 / 临时文件）
   ```
2. **清理包管理器缓存**：
   ```powershell
   uv cache clean
   pip cache purge
   npm cache clean --force
   pnpm store prune
   ```
3. **盘查 `%USERPROFILE%\.cache` 占用大户**（先看再清，不盲目全删）：
   ```powershell
   Get-ChildItem "$env:USERPROFILE\.cache" -Directory -Force | ForEach-Object {
       $bytes = (Get-ChildItem $_.FullName -Recurse -Force -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum
       [PSCustomObject]@{ SizeMB = [math]::Round($bytes / 1MB, 1); Name = $_.Name; Path = $_.FullName }
   } | Sort-Object SizeMB -Descending | Format-Table -AutoSize
   ```
4. **按需关闭休眠文件**（仅用睡眠/关机时立省约 8~16 GB）：`powercfg /h off`（恢复用 `powercfg /h on`）。
5. **办公与即时通讯缓存**：**严禁直接删除 `AppData` 下软件目录**，务必在微信 / 飞书 / 钉钉 / QQ / WPS 客户端设置内清理缓存或将文件存储路径迁至 `<App_Data>\<软件名>\`。
