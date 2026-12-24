# `workspace-hub-template` 完整使用与操作说明（`USAGE_GUIDE.md`）

> **适用版本**：v3.2（动态分区 + 任意/仓外 `hub_root` + 双层安全护栏 + 零第三方依赖）  
> **阅读建议**：首次上手只需按 **§一 → §二（方案 A 或 B 二选一）→ §三（首次部署）** 顺序操作，约 5~10 分钟即可全链路跑通；如需自定义分区或遇报错，直接查 **§四** 与 **§六**。

---

## 一、这套框架能解决什么问题 & 环境前置要求

### 1.1 核心定位（「导航仪 + 调度台 + 安全保险丝」）
- **单源导航与排程**：用 [registry/projects.yaml](./registry/projects.yaml) 管理活跃项目，用 [HUB.md](./HUB.md) / [queue/QUEUE.md](./queue/QUEUE.md) / [active/BOARD.md](./active/BOARD.md) 控制 WIP 1+1，不干涉具体项目内部技术栈（项目完全自治）。
- **双层全局 Git 安全护栏（Fail-Closed）**：
  - `pre-commit`：提交前拦截密钥、`>20 MB` 大文件、`**/data/*`、禁传后缀、Gitleaks 扫描及仓外私有词表（`~/.config/git/local_patterns.json`）；
  - `pre-push`：工作区内（及仓外 `hub` 本体）推送外网远端，**只认 `projects.yaml` 精确匹配且 `sync: github`**（或本机 `allowed_push_hosts`），防止工作业务仓或纯本地仓误推公网。
- **跨机多工具防误删反查（`--who-uses`）**：删除或改名任意目录前，递归核查本机 AGY / DSH / Git / Worktree / SourceGit / Orca 与跨机脱敏快照，防删坏历史对话或丢失未提交改动。
- **零重依赖 & 日常对话零注入**：核心引擎仅用 Python 3.8+ 标准库、PowerShell 与 Git；内置 AGY 导航面板预编译单文件 `ui/dist/panel.html` 开箱即用，且全部工具声明 `visibility: ["app"]`、Skill 关闭自动注入。

### 1.2 Windows 环境前置检查
在终端运行以下命令核对前置依赖（全部缺省可通过 `winget` 一键安装）：

```powershell
pwsh --version        # PowerShell 7（推荐：winget install Microsoft.PowerShell）
py -3 --version       # Python 3.8+（零第三方 pip 包依赖）
git --version         # Git for Windows（winget install Git.Git）
gitleaks version      # 全局 pre-commit 第二层扫描（winget install Gitleaks.Gitleaks）
```

> **说明**：日常使用、体检、部署与打开 AGY 导航面板**不需要安装 Node.js**（`plugins/workspace-navigator/ui/dist/panel.html` 已预构建入仓）。只有当你自行修改 `plugins/workspace-navigator/ui/src/` 前端源码并重新打包时，才需要 Node.js 执行 `npm run build`。

---

## 二、获取与起步（方案 A / 方案 B 二选一）

### 方案 A · 收到或下载离线纯净 ZIP 包上手

适合不想先建 GitHub 仓库、处于受限网络环境，或收到朋友直接分享的 `workspace-hub-template-*.zip` 离线包。

1. **选择工作区根与解压位置**（三选一，全部原生支持）：
   - **默认位置（推荐）**：将压缩包内的根目录解压并重命名为 `D:\Workspace\40_Env\workspace_ops\workspace_hub`
   - **工作区内自定义子目录**：如 `D:\Workspace\Tools\workspace_hub`
   - **工作区外独立目录**：如 `D:\MyHub\workspace_hub`
   > 确认解压后该目录根下直接能看到 `HUB.md`、`ops/deploy.ps1` 与 `registry/projects.yaml`（避免多套一层同名目录）。
2. **初始化为你自己的 Git 仓库（强烈推荐，便于版本追踪与多机同步）**：
   ```powershell
   cd "<你的 workspace_hub 目录>"
   git init -b main
   git add .
   git commit -m "chore: init personal workspace_hub from v3.2 template"
   ```
   > 暂不托管到 GitHub 也可以纯本地运行；若在首次运行 `check_workspace.py` 前尚未绑定远端，可先将 `registry/projects.yaml` 中 `workspace_hub` 与 `workspace_navigator` 的 `sync` 暂设为 `local_git`，待绑定**私有** GitHub 仓库后再改回 `github`。
3. **后续收到新版离线 ZIP 如何增量升级（绝不冲掉个人数据）**：
   - 将新版 ZIP 解压到临时目录；
   - **仅覆盖框架引擎与规范文件**：`ops/`、`infra/git_guard/`、`infra/specs/`、`plugins/workspace-navigator/`、`USAGE_GUIDE.md`、`INIT.md`；
   - **务必保留你自己的 5 类个人文件**：`registry/projects.yaml`、`registry/placement.json`（按需对照新字段手动合并）、`HUB.md`、`queue/QUEUE.md`、`active/BOARD.md`、`infra/REVIEW.md`、`infra/machines/snapshots/*.json`；
   - 你的单机配置在仓外 `~/.config/workspace-hub/local.json` 与 `~/.config/git/local_patterns.json`，升级永远不会被覆盖；
   - 覆盖完成后，在主工作树根目录重跑 `pwsh -File ops/deploy.ps1` → 重启 AGY MCP Server → 运行 `py -3 -B ops/check_workspace.py` 验收。

---

### 方案 B · 通过 GitHub Template（`Use this template`）或 `git clone` 上手与持续升级

适合习惯用 GitHub 管理多台电脑同步、并希望未来能从上游模板仓拉取引擎升级的用户。

#### B.1 首次建仓与克隆（推荐使用 `Use this template`）
1. 打开模板仓库 GitHub 页面，点击右上角绿色按钮 **`Use this template` → `Create a new repository`**；
2. 仓库名建议填 `workspace-hub`，**可见性务必选择 `Private`（私有）**（个人工作区登记表、看板与跨机快照不要公开暴露）；
3. 克隆到本地目标路径（默认 `<WORKSPACE_ROOT>\40_Env\workspace_ops\workspace_hub`，或任意/仓外目录）：
   ```powershell
   git clone https://github.com/<你的用户名>/workspace-hub.git "D:\Workspace\40_Env\workspace_ops\workspace_hub"
   cd "D:\Workspace\40_Env\workspace_ops\workspace_hub"
   ```
   > *若采用直接 `git clone <模板仓 URL>` 起步*：请立即执行 `git remote rename origin upstream`，随后 `git remote add origin https://github.com/<你的用户名>/workspace-hub.git` 指向你自己的**私有**仓库并推送。

#### B.2 后续如何从上游模板仓同步框架升级（安全不冲个人数据）
模板仓只发布通用框架升级，不包含个人数据；你可以在本机挂载一个只读的 `upstream` 远端按需合入引擎更新：

```powershell
# 1. 首次挂载上游模板仓（只需做一次）
git remote add upstream <模板仓的 GitHub URL>
git remote set-url --push upstream DISABLED   # 防手滑推回模板仓

# 2. 需要升级时，确认当前工作树干净，拉取上游元数据
git status --short
git fetch upstream

# 3. 查看上游变更了哪些引擎文件（推荐按路径精准合入，绝不盲目覆盖 projects.yaml / HUB.md）
git diff --stat HEAD..upstream/main -- ops/ infra/git_guard/ plugins/workspace-navigator/ USAGE_GUIDE.md INIT.md

# 4. 精准提取上游框架更新（保留你的 projects.yaml、placement.json、HUB/QUEUE/BOARD 与 snapshots）
git checkout upstream/main -- ops/ infra/git_guard/ plugins/workspace-navigator/ USAGE_GUIDE.md INIT.md
git status --short

# 5. 审核 Diff 无误后提交，并重跑一键部署
git commit -m "chore(hub): sync framework updates from workspace-hub-template"
pwsh -File ops/deploy.ps1
py -3 -B ops/check_workspace.py
```

---

## 三、首次 `ops/deploy.ps1` 部署与全链路验收

### 3.1 准备你的工作区根目录（零空壳原则）
如果还没有现成工作区，先建顶层目录（只建一级目录，二级及以下随真实项目按需创建）：

```powershell
$WorkspaceRoot = "D:\Workspace"   # 可改成任意盘符/路径
foreach ($d in @("00_Inbox", "10_Work", "20_Dev", "30_Knowledge", "40_Env", "90_Archive")) {
    New-Item -ItemType Directory -Path (Join-Path $WorkspaceRoot $d) -Force | Out-Null
}
```
> 若你已有现成目录且不想重命名，跳过建目录，直接看 **§四** 配置自定义 `placement.json` 即可零搬家接管。

### 3.2 一键部署（必须在主工作树根目录执行）
```powershell
cd "<你的 workspace_hub 目录>"

# 示例 1：默认路径部署（父目录为 workspace_ops 时可自动推导 WorkspaceRoot）
pwsh -File ops/deploy.ps1 -MachineId home

# 示例 2：自定义子路径或工作区外独立目录部署（务必显式传入 -WorkspaceRoot）
pwsh -File ops/deploy.ps1 -MachineId home -WorkspaceRoot "D:\Workspace"
```

**参数与规则说明**：
- `-MachineId`：2~24 位字母/数字/短横线/下划线短名（如 `home`、`office`、`laptop`），**严禁填写企业资产号或真实主机名**；
- `ops/deploy.ps1` **允许仓外 `hub` 正常部署**，但会精准拒绝在 Linked Git Worktree（`.git` 为文件）中执行，防止实验分支污染宿主机全局配置；
- 部署完成后会自动完成 4 项本机配置（**均在仓外，不污染你的 Git 工作树**）：
  1. 写入/更新 `~/.config/workspace-hub/local.json`（保留已有的 `extra_roots`、`ignored_agy_orphans` 与 `sourcegit_pref_path`）；
  2. 将 `infra/git_guard/` 5 文件以 LF 行尾部署至 `~/.config/git/`，并全局绑定 `core.excludesfile` 与 `core.hooksPath`；
  3. 若本机装有 Antigravity（`~/.gemini`），同步 7 个运行文件至实目录插件；若装有 DSH/共享 Agents（`~/.dsh` 或 `~/.agents`），建立单一源 `SKILL.md` 的 NTFS Junction；未安装则优雅跳过；
  4. 幂等更新 PowerShell 7 与 PowerShell 5.1 双 `$PROFILE`，挂载 `goto` 快捷跳转命令。

### 3.3 验收 4 条黄金命令
1. **如使用 AGY**：立即在 Antigravity 中**刷新 / 重启 `workspace-navigator` MCP Server**；
2. 新开 PowerShell 终端依次运行：
   ```powershell
   # 1) 全隔离 10 项沙盒自测（验证所有引擎与护栏，零污染本机）
   py -3 -B ops/selftest_sandbox.py

   # 2) 本机 6 项纯只读体检
   py -3 -B ops/check_workspace.py

   # 3) 仓内 Markdown 断链自检
   pwsh -File ops/check_md_links.ps1

   # 4) 验证动态 goto 命令
   goto -PrintPath hub
   goto -List
   ```
3. 确认 0 ERROR 后，显式生成首份本机脱敏绑定与空间快照：
   ```powershell
   py -3 -B ops/check_workspace.py --update-snapshots
   py -3 -B ops/check_workspace.py --stats --update-snapshots
   ```

---

## 四、个性化配置：自定义分区、登记项目、私有规则与主力 AI

### 4.1 自定义分区（`registry/placement.json` v2）
打开 [registry/placement.json](./registry/placement.json)，按你的实际目录名编辑 `zones[]`，每个分区控制 3 个布尔策略位：

| 策略位 | `true` 时的行为 | 典型适用区 |
|---|---|---|
| `sensitive` | ① 体检严检未登记仓的外网远端与本地 `core.hooksPath` 覆盖（报 `SECURITY BOUNDARY`）；② 跨机绑定快照对未登记子路径自动截断（默认 2 层，可用 `sanitize_depth` 调整） | `10_Work` / `Company` |
| `skip_git_scan` | 未登记 `.git` 扫描自动跳过该区，不产生告警 | `90_Archive` / `Cold` |
| `public_sanitize` | 全局 `pre-commit` 本地私有规则（`~/.config/git/local_patterns.json`）的默认生效区（注：`workspace_hub` 本体无论在何处一律激活全部私有规则） | `20_Dev` / `40_Env` / `Code` |

**重要联动**：`scenarios[].path_template` 使用 `{zone:<key>}` 引用 `zones[].key`（例如 `{zone:work}/{group}/{project}`）。如果你删除或改名了某个区 `key`，请同步更新或删掉引用该 `{zone:<key>}` 的 `scenarios` 条目，否则 `[1/6]` 体检会报 `unresolved {zone:...}`。

> **让 AI 零搬家接管现有工作区的参考提示词**：  
> 「请先读取本仓 `INIT.md`、`registry/placement.json` 和 `registry/projects.yaml`。我的工作区根目录在 `D:\MyWork`，现有顶层目录是 `[A, B, C]`，不要移动或重命名现有目录，请帮我设计对应的 `placement.json` v2 分区策略位与首批活跃项目 `projects.yaml` 登记清单，确认后再落盘并用 `check_workspace.py` 验收。」

### 4.2 登记活跃项目（`registry/projects.yaml`）
按需在 [registry/projects.yaml](./registry/projects.yaml) 追加你的活跃项目（不登记已冷存目录，不预建空壳）：
- `domain`：`hub`（总控自身）/ `queue`（规划或大改施工中）/ `active`（在用稳定项目）；
- `sync`：
  - `github`：允许推送外网 GitHub（须配置 `origin` 远端）；
  - `local_git`：纯本地 Git 仓，全局 `pre-push` 硬拦外网推送（跨机同步只走离线 `--bare` 或 `git bundle`）；
  - `manual`：非 Git 普通目录。

### 4.3 仓外本机私有敏感词与内网放行白名单（可选）
如需防止把公司内部表名、域名等误提交到公开区或 `workspace_hub`，或需要放行公司内网 Git 域名推送，在仓外创建 `~/.config/git/local_patterns.json`（**永不入 Git**）：

```json
{
  "allowed_push_hosts": [
    "gitlab.internal.example"
  ],
  "rules": [
    {
      "name": "internal_table_prefix",
      "pattern": "\b(?:dwd|ods)_secret_prefix_[a-z0-9_]+",
      "zones": ["dev", "env"]
    }
  ]
}
```
> 说明：`zones` 支持写区 `key`（如 `dev`）或顶层目录名（如 `20_dev`），精确匹配相对 `WORKSPACE_ROOT` 的第一级目录；对 `workspace_hub` 本体则自动启用全部私有规则，无视 `zones` 限制。

### 4.4 切换主力治理 AI（30 秒零代码）
打开 [AGENTS.md](./AGENTS.md) §2 第 4 条，将「当前主力治理者：**AGY**」改为你的主力工具（如 `DSH` / `Claude Code` / `Codex`），并在 [HUB.md](./HUB.md) §三决策表追加 1 行记录即可。注意：若从 AGY 切换，**AGY 侧边栏旧工作区只冻不删**（移除会连带永久删除历史对话与 `brain/`）。

---

## 五、日常高频操作与多机同步速查

| 场景 | 命令 / 动作 |
|---|---|
| 快捷跳转项目目录 | `goto <id\|alias>` · `goto -List -Domain active` · `goto -List -Zone dev` · `goto -PrintPath hub` |
| 日常纯只读体检 | `py -3 -B ops/check_workspace.py --strict-dirty` |
| 删/改名任意目录前反查绑定 | `py -3 -B ops/check_workspace.py --who-uses <路径\|id>` |
| 按需统计各区与项目占用 | `py -3 -B ops/check_workspace.py --stats` |
| 显式更新本机绑定/空间快照 | `py -3 -B ops/check_workspace.py --update-snapshots` / `--stats --update-snapshots` |
| 第 2 台电脑接入 / 滚动升级 | `git pull --rebase` → `pwsh -File ops/deploy.ps1 -MachineId <本机短名>` → 重启 AGY MCP Server → `py -3 -B ops/check_workspace.py` |
| 仅作结构化只读查询（供 CLI Agent） | `py -3 -B ops/check_workspace.py --json` / `--who-uses <id> --json` / `--stats --json` |

---

## 六、常见排障速查表

| 现象 / 报错 | 根因 | 处置方式 |
|---|---|---|
| `pre-commit` 报 `gitleaks not found in PATH (Fail-Closed)` | 本机未装 `gitleaks` 或新装后未重开终端 | 执行 `winget install Gitleaks.Gitleaks` 并重开终端（紧急跳过仅限明确知情时设 `SKIP_GITLEAKS=1`） |
| `pre-push` 报 `unregistered repo ... is blocked` 或 `has sync='local_git'` | 仓库未登记为 `sync: github`（全局安全闸门默认 Fail-Closed） | 确认该仓允许外网推送后，在 `registry/projects.yaml` 登记并设 `sync: github`；若为内网合法主机，将其域名加入 `~/.config/git/local_patterns.json` 的 `allowed_push_hosts` |
| `pre-push` 报 `Cannot resolve WORKSPACE_HUB_ROOT` | 尚未部署 `~/.config/workspace-hub/local.json` 或指针丢失 | 在主工作树根目录重新执行 `pwsh -File ops/deploy.ps1` |
| `deploy.ps1` 报 `Refusing to run inside linked git worktree` | 在并行 Worktree（`.git` 为文件）中误跑部署 | 切回主工作树根目录重跑 `ops/deploy.ps1` |
| `deploy.ps1` 报 `Refusing to overwrite existing hub_root` | 本机已绑定另一个仍存在的正式 `hub_root`（防模板仓或副本误跑覆盖） | 回到原正式 `hub_root` 目录执行部署；仅在确需迁移时显式传入 `pwsh -File ops/deploy.ps1 -SwitchHubRoot` |
| `deploy.ps1` 报 `无法自动推导 WORKSPACE_ROOT` | `hub` 不在 `workspace_ops/` 子目录下且尚无 `local.json` | 显式传入 `-WorkspaceRoot "<你的工作区根目录>"` 再执行 |
| `[1/6]` 报 `unresolved {zone:...}` 或 `duplicate zone` | 精简/改名 `zones[]` 后忘记同步 `scenarios[].path_template` | 对照报错修改或删除引用已删区键的 scenario |
| `[3/6]` 报 `sync=github repo missing origin remote` | 登记了 `sync: github` 但该仓库尚未配置 `origin` 远端 | 绑定私有远端 `git remote add origin <URL>`，或暂将 `sync` 改为 `local_git` |
| `[5/6]` 报 `global git guard drift` 或 `[6/6]` 报 AGY 文件不一致 | 更新了仓库内的 `git_guard` 或导航插件，但未重跑部署 | 在主工作树重跑 `pwsh -File ops/deploy.ps1`，随后重启 AGY MCP Server |
| `[6/6]` 报 `ui/dist/panel.html may be stale` | 修改了 `plugins/workspace-navigator/ui/src/` 但未重建 | 进入 `plugins/workspace-navigator/ui/` 运行 `npm run build`，再跑 `ops/deploy.ps1` |
| `pre-commit` 命中 `local sensitive rule` 误拦了无害说明 | B1 规则对 `workspace_hub` 全量启用私有词检测 | 确认不含真实敏感信息后调整措辞，或在确属无害说明的行尾加 `guard:allow-local-pattern` |
| PowerShell 新终端里找不到 `goto` | 部署时传了 `-SkipProfile`，或尚未重开终端 | 不带 `-SkipProfile` 运行 `pwsh -File ops/deploy.ps1` 并新开 PowerShell 终端 |
