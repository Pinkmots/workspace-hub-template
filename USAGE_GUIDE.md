# `workspace-hub-template` 完整使用与操作说明（`USAGE_GUIDE.md`）

> **适用版本**：`v3.4`（单 `main` 轻默认 · 动态分区 v2 · 任意/仓外 `hub_root` · 静态冻结 Fork & Own）  
> **阅读建议**：只想先用纯文本导航与任务看板（L1 / L2），直接按 [README.md](./README.md) 复制 AI 启动 Prompt 即可，无需看脚本章节；如需启用 Windows 自动化脚本、自定义分区、仓外 `hub`、全局 `git_guard` 或排查报错，按本文查阅。

---

## 一、框架分层与环境前置

### 1.1 核心定位（「导航仪 + 调度台 + 安全保险丝」）
- **L1 空间导航（纯文本，全平台通用）**：用 [registry/projects.yaml](./registry/projects.yaml) 维护项目级目录索引，用 [registry/placement.json](./registry/placement.json) 维护分区骨架与落位规则；找具体文件时先定项目再检索。
- **L2 任务统筹（纯文本，全平台通用）**：用 [HUB.md](./HUB.md) / [queue/QUEUE.md](./queue/QUEUE.md) / [active/BOARD.md](./active/BOARD.md) 管住 WIP 1+1，不干涉具体项目内部技术栈（项目完全自治）。
- **L3 进阶脚本与护栏（按需显式 Opt-in，Windows + PowerShell 7 验证）**：
  - `ops/deploy.ps1` 轻默认：仅写入仓外 `~/.config/workspace-hub/local.json` 并可选挂载 PowerShell `goto` 快捷跳转，**默认不修改全局 Git 配置、不安装 IDE 插件、单机允许 `machine_id` 留空**；
  - `ops/check_workspace.py`：纯只读体检、删改目录前 `--who-uses` 递归多工具反查、`--stats` 有界空间统计、多机 `--update-snapshots`；未启用的进阶项自动 `SKIP (optional)`；
  - `-EnableGitGuard`（按需）：部署双层全局 Git 护栏（`pre-commit` + `pre-push`）；
  - `-EnablePlugin`（按需）：同步 AGY MCP App 预编译导航面板与 DSH 共享手动 Skill（日常对话 0 token 注入）。

### 1.2 Windows 脚本环境前置（仅 L3 脚本需要）
```powershell
pwsh --version        # PowerShell 7（winget install Microsoft.PowerShell）
py -3 --version       # Python 3.8+（零第三方 pip 依赖）
git --version         # Git for Windows（winget install Git.Git）
```
- **`gitleaks` 仅在开启 `-EnableGitGuard` 时需要**：`winget install Gitleaks.Gitleaks`；轻默认部署与体检不要求安装 `gitleaks`。
- **Node.js 日常不需要**：`plugins/workspace-navigator/ui/dist/panel.html` 已预构建入仓，仅在你自行修改 `ui/src/` 并重建时才需要 `npm run build`。

---

## 二、获取仓库与 3 条起步路径（Fork & Own）

> **重要提醒**：本模板自 `v3.4.0` 起**永久静态冻结**，获取后归你完全自主维护（**Fork & Own**），不提供后续上游同步或安全维护承诺。建立个人仓库时**务必设为 `Private`（私有）**。

### 2.1 获取方式（二选一）
1. **GitHub Template（推荐多机同步）**：在模板仓页面点击 **`Use this template` → `Create a new repository`**，可见性选 **`Private`**，克隆到本地目标目录。
2. **离线 ZIP 下载**：下载模板压缩包并解压到目标目录（确认目录根下直接能看到 `HUB.md`、`ops/deploy.ps1` 与 `registry/projects.yaml`，避免多套一层目录）；后续可按需执行 `git init -b main` 纳入本地版本控制。

### 2.2 `hub` 存放位置（三种全部原生支持）
本引擎通过全链路 `hub_root` 透传与统一路径解析（`resolve_project_path`），原生支持三种存放位置：
- **默认位置**：`<WORKSPACE_ROOT>\40_Env\workspace_ops\workspace_hub`
- **工作区内任意子路径**：如 `<WORKSPACE_ROOT>\Tools\my_hub`
- **工作区外独立目录**：如 `D:\MyHub\workspace_hub`（`ops/deploy.ps1` **绝不拒绝仓外 hub**）

### 2.3 3 条起步路径（按需任选其一）
- **路径 A · 沿用默认 6 大区开箱起步**：保留 [registry/placement.json](./registry/placement.json) 默认 6 区预设（`00_Inbox` / `10_Work` / `20_Dev` / `30_Knowledge` / `40_Env` / `90_Archive`），只建你当下实际用到的一级目录（遵循零空壳原则）。
- **路径 B · 手动自定义分区（v2 动态策略位）**：直接按习惯修改 `registry/placement.json` 的 `zones[]` 与策略位（见 §四）。
- **路径 C · 让 AI 零搬家接管现有工作区（推荐）**：直接复制 [README.md](./README.md) 中的 **L1 启动 Prompt** 交给你的主力 AI，零物理搬家完成分区映射与首批项目登记，并将 3 行**用户级全局指令指针**贴入 `~/.claude/CLAUDE.md` / `~/.gemini/GEMINI.md` / `~/.codex/AGENTS.md`。

---

## 三、Windows 部署与全链路验收

### 3.1 轻默认部署（推荐新手与单机起步）
必须在主工作树根目录执行（脚本会精准拒绝在 Linked Git Worktree 中运行，并拒绝无 `-SwitchHubRoot` 时误覆盖已有活跃 `hub_root`）：

```powershell
cd "<你的 workspace_hub 目录>"

# 默认轻部署：仅写仓外 ~/.config/workspace-hub/local.json + 挂载 PowerShell 7 / 5.1 的 goto
pwsh -File ops/deploy.ps1 -WorkspaceRoot "D:\Workspace"
```
> 若 `hub` 放在 `<WORKSPACE_ROOT>\40_Env\workspace_ops\workspace_hub` 默认路径下，可省略 `-WorkspaceRoot` 自动推导；若不希望修改 PowerShell `$PROFILE`，可追加 `-SkipProfile`。

### 3.2 进阶显式 Opt-in（多机同步 / 全局 Git 护栏 / 导航面板）
按需组合以下参数（均为可选，互不强绑）：
- **`-MachineId <短名>`**：多台电脑启用跨机快照时传入（2~24 位字母/数字/短横线/下划线，如 `home` / `office`，禁止 `local` / `default` / `unconfigured` 及真实资产主机名）；单机可留空。
- **`-EnableGitGuard`**：将 `infra/git_guard/` 5 文件 LF 归一化部署到 `~/.config/git/` 并全局绑定 `core.excludesfile` 与 `core.hooksPath`。
  > **启用前必读**：内置 `git_guard` 为**严苛风控/数据科学参考实现**，默认硬拦截 `.csv` 及任意路径下的 `**/data/*`（会误拦普通工程的 `src/data/*.py` 等目录），且启用后依赖 `gitleaks`。请先阅读 [infra/git_guard/README.md](./infra/git_guard/README.md) 按自身技术栈裁剪 `FORBIDDEN_EXTS` 与 `_is_blocked_data_path` 后再开启！
- **`-EnablePlugin`**：若本机装有 Antigravity（`~/.gemini`）同步 7 文件至实目录插件；若装有 DSH/共享 Agents（`~/.dsh` 或 `~/.agents`）建立单一源 `SKILL.md` 的 NTFS Junction。启用后如使用 AGY，务必**刷新 / 重启 `workspace-navigator` MCP Server**。

```powershell
# 全量进阶示例（多机 + 已审阅裁剪的 git_guard + 导航面板）
pwsh -File ops/deploy.ps1 -MachineId home -WorkspaceRoot "D:\Workspace" -EnableGitGuard -EnablePlugin
```

### 3.3 验收命令
新开 PowerShell 终端依次运行：
```powershell
# 1) 本机 6 项纯只读体检（离线 ZIP 0 ERROR 0 WARN；GitHub 克隆 0 ERROR 1 引导 WARN；未启用项自动 SKIP）
py -3 -B ops/check_workspace.py

# 2) 仓内 Markdown 断链自检
pwsh -File ops/check_md_links.ps1

# 3) 验证动态 goto 命令（未传 -SkipProfile 时）
goto -PrintPath hub
goto -List

# 4) （可选）全隔离沙盒端到端自测（零污染本机配置）
py -3 -B ops/selftest_sandbox.py
```

若配置了 `-MachineId`，可显式生成首份本机脱敏快照：
```powershell
py -3 -B ops/check_workspace.py --update-snapshots
py -3 -B ops/check_workspace.py --stats --update-snapshots
```

---

## 四、个性化配置：自定义分区、仓外 `hub` 边界与项目登记

### 4.1 自定义分区（`registry/placement.json` v2）
打开 [registry/placement.json](./registry/placement.json)，按你的实际目录名编辑 `zones[]`，每个分区控制 3 个布尔策略位：

| 策略位 | `true` 时的行为 | 典型适用区 |
|---|---|---|
| `sensitive` | ① 体检严检该区未登记/手动仓的外网远端与本地 `core.hooksPath` 覆盖（报 `SECURITY BOUNDARY`）；② 跨机绑定快照对未登记子路径自动截断（默认 2 层，可用 `sanitize_depth` 调整） | `10_Work` / `Company` |
| `skip_git_scan` | 未登记 `.git` 扫描自动跳过该区，不产生告警 | `90_Archive` / `Cold` |
| `public_sanitize` | 全局 `pre-commit` 本地私有规则（`~/.config/git/local_patterns.json`）的默认生效区（注：`workspace_hub` 本体默认激活全部私有规则，除非规则显式设 `"exclude_hub": true`） | `20_Dev` / `40_Env` / `Code` |

**联动约束**：`scenarios[].path_template` 使用 `{zone:<key>}` 引用 `zones[].key`。若删改了某个区 `key`，请同步更新或删除引用旧 `{zone:<key>}` 的 `scenarios` 条目，否则 `[1/6]` 体检会报 `unresolved {zone:...}`。

### 4.2 仓外 `hub` 与跨机快照边界
- 仓外 `hub` 在 Python 引擎与 `ops/goto.ps1` 中统一归区为 `other`；`goto -PrintPath hub`、`--who-uses hub`、`--stats`、`pre-push`、`pre-commit` 与面板文档预览全部自动定位到真实 `hub_root`。
- 跨机绑定快照（`infra/machines/snapshots/<machine_id>.bindings.json`）的 `sources.*.paths` **仅保留 `WORKSPACE_ROOT` 内的脱敏相对路径**（绝不泄露仓外或宿主机绝对路径），同时 `present_projects` 通过 `resolve_project_path` 正常收录仓外在位的 `workspace_hub`。

### 4.3 登记活跃项目（`registry/projects.yaml`）
按需在 [registry/projects.yaml](./registry/projects.yaml) 追加项目级目录（不登记零散文件、不登记冷存目录、不预建空壳）：
- `domain`：`hub`（总控自身）/ `queue`（施工中或大改）/ `active`（在用稳定）；
- `sync`：
  - `manual`：非 Git 目录，或暂未开启 `git_guard` 的默认态（在非敏感区挂了外网远端时仅报 1 条温和引导 WARN）；
  - `github`：允许推送外网 GitHub（须配置 `origin` 远端；启用 `git_guard` 后建议为托管在私有 GitHub 的 `workspace_hub` 改设 `sync: github`）；
  - `local_git`：纯本地 Git 仓，体检与 `pre-push` 硬拦外网推送（离线同步只走 `--bare` 或 `git bundle`）。

### 4.4 仓外本机私有敏感词与内网放行白名单（可选，启用 `git_guard` 时生效）
在仓外创建 `~/.config/git/local_patterns.json`（**永不入 Git**；格式错误或非法正则将触发 **Fail-Closed** 并报出精确行列号）：

```json
{
  "allowed_push_hosts": [
    "gitlab.internal.example"
  ],
  "rules": [
    {
      "name": "internal_table_prefix",
      "pattern": "\\b(?:dwd|ods)_secret_prefix_[a-z0-9_]+",
      "zones": ["dev", "env"]
    },
    {
      "name": "dev_only_keyword",
      "pattern": "\\binternal_project_codename\\b",
      "zones": ["dev", "env"],
      "exclude_hub": true
    }
  ]
}
```
> 说明：`zones` 支持写区 `key` 或一级目录名；`pre-commit` 会同时扫描暂存正文与暂存相对路径/文件名；默认对 `workspace_hub` 本体生效全部规则，若某词在私有 `workspace_hub` 导航元数据中合法出现、但禁止泄露到 `20_Dev` / 公开仓，可设 `"exclude_hub": true`。

### 4.5 既有老用户：从 v1 `placement.json` 平滑升级到 v2
旧版 `schema_version: 1`（无 3 个布尔策略位、保留 `git_remote_policy`）仍可零报错运行，仅在 `[1/6]` 输出 1 条升级提示（`[WARN]`）。升级到 v2 只需 4 步：① `schema_version` 改为 `2`；② 为每个区补齐 `sensitive` / `skip_git_scan` / `public_sanitize`；③ 将 `scenarios[].path_template` 首段改写为 `{zone:<key>}`；④ 删除顶层旧 `git_remote_policy` 对象。

---

## 五、日常高频操作速查

| 场景 | 命令 / 动作 |
|---|---|
| 快捷跳转项目目录 | `goto <id\|alias>` · `goto -List -Domain active` · `goto -List -Zone dev` · `goto -PrintPath hub` |
| 日常纯只读体检 | `py -3 -B ops/check_workspace.py --strict-dirty` |
| 删/改名任意目录前反查绑定 | `py -3 -B ops/check_workspace.py --who-uses <路径\|id>` |
| 按需统计各区与项目占用 | `py -3 -B ops/check_workspace.py --stats` |
| 显式更新本机绑定/空间快照 | `py -3 -B ops/check_workspace.py --update-snapshots` / `--stats --update-snapshots` |
| 第 2 台电脑接入 / 滚动更新 | `git pull --rebase` → `pwsh -File ops/deploy.ps1 -MachineId <本机短名>`（按需附加 `-EnableGitGuard` / `-EnablePlugin`）→ `py -3 -B ops/check_workspace.py` |
| 结构化只读查询（供 CLI Agent） | `py -3 -B ops/check_workspace.py --json` / `--who-uses <id> --json` / `--stats --json` |

---

## 六、常见排障速查表

| 现象 / 报错 | 根因 | 处置方式 |
|---|---|---|
| `[3/6]` 报 `has .git with network remote ... while sync='manual'`（WARN） | 通过 GitHub Template 克隆起步，`projects.yaml` 默认 `sync: manual` | 仅作温和提醒，不影响 PASS；如托管在私有 GitHub 且计划启用 `git_guard`，将 `workspace_hub` 的 `sync` 改为 `github` 即可消除 |
| `[5/6]` 或 `[6/6]` 显示 `SKIP (optional)` | 轻默认部署未启用全局 `git_guard` 或导航插件 | 正常现象；按需传入 `-EnableGitGuard` 或 `-EnablePlugin` 即可启用 |
| `pre-commit` 报 `failed to load local_patterns.json (Fail-Closed)` | `~/.config/git/local_patterns.json` 存在 JSON 语法错误或非法正则 | 按报错中的文件路径与行列号/规则名修复 JSON 后重试；紧急提交其他仓库可用 `git commit --no-verify` 临时绕过 |
| `pre-commit` 报 `gitleaks not found in PATH (Fail-Closed)` | 开启了 `-EnableGitGuard` 但本机未装 `gitleaks` | 执行 `winget install Gitleaks.Gitleaks` 并重开终端（紧急跳过仅限明确知情时设 `SKIP_GITLEAKS=1`） |
| `pre-commit` 拦截了 `src/data/*.py` 或项目内正常 `.csv` | 内置 `git_guard` 为严苛风控/数据科学参考实现 | 按自身技术栈调整 `infra/git_guard/hooks/pre_commit_secret_guard.py` 的 `FORBIDDEN_EXTS` / `_is_blocked_data_path` 与 `ignore`，再重跑 `ops/deploy.ps1 -EnableGitGuard` |
| `pre-push` 报 `unregistered repo ... is blocked` 或 `has sync='local_git'` | 仓库未登记为 `sync: github`（全局安全闸门 Fail-Closed） | 确认允许外网推送后，在 `registry/projects.yaml` 登记并设 `sync: github`；内网合法主机域名加入 `local_patterns.json` 的 `allowed_push_hosts` |
| `deploy.ps1` 报 `Refusing to run inside linked git worktree` | 在并行 Worktree（`.git` 为文件）中误跑部署 | 切回主工作树根目录重跑 `ops/deploy.ps1` |
| `deploy.ps1` 报 `Refusing to overwrite existing hub_root` | 本机已绑定另一个仍存在的正式 `hub_root` | 回到原正式 `hub_root` 执行部署；仅确需迁移时显式传入 `-SwitchHubRoot` |
| `deploy.ps1` 报 `无效的 machine_id` | 传入了非法字符、长度不符或占位词 `local` / `default` | 改传 2~24 位合法短名（如 `-MachineId home`），或单机直接省略 `-MachineId` |
| `[5/6]` 报 `global git guard drift` 或 `[6/6]` 报 AGY 文件不一致 | 更新了仓库内钩子或插件，但未重新同步 | 重跑 `pwsh -File ops/deploy.ps1 -EnableGitGuard` 或 `-EnablePlugin`（并重启 AGY MCP Server） |
| `pre-commit` 命中 `local sensitive rule` 误拦了无害说明 | 默认 B1 规则对 `workspace_hub` 启用全部私有规则 | 调整措辞、在无害行尾加 `guard:allow-local-pattern`，或对仅限公开/开发仓生效的规则添加 `"exclude_hub": true` |
| PowerShell 新终端里找不到 `goto` | 部署时传了 `-SkipProfile`，或尚未重开终端 | 不带 `-SkipProfile` 运行 `pwsh -File ops/deploy.ps1` 并新开 PowerShell 终端 |
