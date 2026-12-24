# Git、SourceGit 与多 Agent 安全协同指南（`git_and_agents.md`）

> **定位**：多端通用的 Git 安全边界、防泄露/防误推护栏、SourceGit 全便携部署、Orca 多 Agent 并行车间（含 Worktree 公私分流与权限降权）以及 Orca ↔ DSH 隔离联动参考规范。  
> **配套阅读**：[workspace_layout.md](./workspace_layout.md) · [dev_and_software.md](./dev_and_software.md) · [git_guard/README.md](../git_guard/README.md)

---

## 一、工具栈分工（角色清晰、互不打架）

| 工具 | 核心定位 | 职责 | 边界 |
|---|---|---|---|
| **Git for Windows** | 底层版本引擎 | 版本管理与 `git worktree` 唯一底座 | 全局挂载 `core.excludesfile` 与 `core.hooksPath` |
| **GitHub CLI (`gh`)** | GitHub 命令行与鉴权桥 | 托管 HTTPS 凭据、建仓、PR/Issue/Actions 查询 | 对外写操作（公开建仓、`push`、`pr merge`）须人工确认 |
| **SourceGit**（绿色便携版） | Git 图形总控台 & **终审质检员** | 看分支拓扑、逐块审 AI Diff、精准暂存、Commit / Push / Merge / 解冲突、查 Worktree | 全便携配置留数据盘，不放进系统盘 |
| **Orca** | **多 Agent 并行车间** | 仅面向独立 `.git` 仓，通过 Worktree 隔离目录并行调度多个 CLI Agent | 不管理无 `.git` 的纯文档目录 |
| **AGY / DSH Desktop** | **主力大脑 & 对话工作台** | 方案设计、分析排查、单线开发与文档整理；可通过 `orca` CLI 反向派工 | 不在同一目录双端并发写同一批文件 |

---

## 二、安全与同步硬护栏（全端必守）

1. **凭据先于版本控制，严禁打印明文密钥**：
   - 任何目录执行 `git init`、首次提交或对外打包前，必须先完成**值级密钥清零**（检查 `.env`、配置文件、Notebook 输出、脚本硬编码常量）；
   - **严禁在终端、日志、截图或报告中打印真实密钥或 Token 值**（卫士输出一律脱敏为 `[REDACTED]`）。
2. **严禁网盘 / Syncthing 直接同步活跃 `.git` 仓库**：
   - 托管远端仓（`sync: github`）一律走标准 `git pull / push`；
   - 纯本地仓（`sync: local_git`）跨机同步只走受控离线 **`git clone --bare` 中转仓**或 **`git bundle`**，**严禁把活跃 `.git` 工作区放进网盘或实时文件同步工具**（极易导致索引与对象库损坏）。
3. **全局 Git 防泄露 + 防误推双层钩子**：
   - 由 [git_guard/](../git_guard/README.md) 统一部署至 `~/.config/git/`：
     - `ignore`（`core.excludesfile`）：兜底拦截 `**/data/*`（放行 `!**/data/schema.md`）、大体积表格/权重/二进制与凭据文件；
     - `pre-commit`：提交前拦截密钥、大文件、禁传后缀与本机私有敏感模式（`~/.config/git/local_patterns.json`）；
     - `pre-push`：推送前按 `registry/projects.yaml` + `registry/placement.json` 校验远端边界（`WORKSPACE_ROOT` 内仅精确匹配 `sync: github` 的仓放行外网远端；`local_git`、`manual` 及未登记 `10_Work/` + `90_Archive/work/` 默认硬拦外网推送；统一使用 `--git-common-dir` 防止 Worktree 绕过，异常 Fail-Closed）。
   - 仓内自定义 `core.hooksPath` 会覆盖全局钩子，`ops/check_workspace.py` 会巡检全工作区本地 `core.hooksPath` 覆盖与全部 `remote / pushurl`。
4. **Worktree 公私分流与隔离边界铁律**：
   - 个人开发仓的并行 Worktree 统一放 **`WORKSPACE_ROOT\20_Dev\_worktrees\`**；
   - 工作区 `10_Work\` 业务仓如接入 Worktree 并行，必须单独隔离至工作区外的 **`<App_Data>\_scratch\worktrees_work\`**；
   - **严禁将任何 `git worktree` 放进 `00_Inbox\`**（防止月底清收件箱时误删代码工作树）；
   - **全工作区禁用 DSH 内置仓内工作树（`.agents/worktrees/`）**：仓内嵌套 `.git` 工作树不仅会触发未登记 `.git` 告警，还可能绕过或污染仓根索引，并行开发一律改用 Orca 或原生 `git worktree` 外置目录；
   - **Worktree 非代码隔离边界**：`git worktree` 仅隔离分支代码树，**不隔离宿主机全局状态**（`~/.config/workspace-hub/local.json`、`~/.config/git/`、AGY 全局插件目录与 PowerShell `$PROFILE`）。因此**未合入主分支的 Worktree 内严禁运行 `ops/deploy.ps1`**，防止把实验分支指针或未验证脚本写坏宿主机全局配置。

---

## 三、Git 底座、`gh` 与 SourceGit 全便携配置

### 3.1 Git 底座核验
```powershell
git --version
gitleaks version
git config --global init.defaultBranch main
git config --list --show-origin | Select-String -Pattern "user\.|credential\.|init\.|autocrlf|excludesfile|hookspath"
```

### 3.2 GitHub CLI (`gh`) 授权与权限边界
- 安装：`winget install -e --id GitHub.cli`，执行 `gh auth login`（选 `GitHub.com` → `HTTPS` → 浏览器授权），完成后重启已打开的 IDE / Agent 继承新 `PATH`。
- 给 AI 使用 `gh` 时：放行只读查询（`gh issue view` / `gh pr view` / `gh run view --log-failed`）与草稿起草（`gh pr create --draft`）；**`gh repo create --public`、`git push`、`gh pr merge` 等对外写操作必须人工确认**。

### 3.3 SourceGit 全便携部署与 Worktree 查看心法
1. **全便携模式**：将绿色解压包放入 `<App_Data>\Portable_Tools\SourceGit\`，并在其下新建空目录 **`data\`**——SourceGit 检测到同级 `data\` 后即开启全便携模式，全部配置（`data\preference.json`）留存数据盘，重装系统零丢失。
2. **分组管理**：左侧按 `10_Work`、`20_Dev`、`30_Knowledge`、`40_Env` 建立虚拟分组，仅拖入独立 `.git` 仓。
3. **Worktree 审查要点**：1 个 Worktree 对应磁盘上 1 个独立文件夹并锁定 1 条分支；主标签页只显示主目录状态，审查某个并行 Worktree 的 Diff 时，在左侧「工作树（Worktrees）」双击对应条目新开标签页即可。

---

## 四、Orca 配置红线与避坑细则

1. **安装与权限降权（🔴 必改）**：
   - 通过 `winget install -e --id StablyAI.Orca` 安装到系统盘默认路径，严禁装进 `WORKSPACE_ROOT`。
   - **权限必须降权**：Orca 默认权限偏宽松（类似 YOLO 自动执行）；装完立刻在 **设置 → 智能体 → 权限** 将终端改为「各智能体自己的设置」、新聊天改为「询问」（或审慎批准），严防未确认的破坏性命令。
2. **工作区目录与公私分流（🔴 必改）**：
   - **设置 → 通用 → 工作区 → 工作区文件夹** 指向 `WORKSPACE_ROOT\20_Dev\_worktrees` 并勾选按项目分文件夹；
   - 若将 `10_Work\` 下业务仓接入 Orca，务必在该仓 **项目设置 → 工作树与文件** 单独覆写工作树路径为 `<App_Data>\_scratch\worktrees_work`。
   - 仅按独立 `.git` 仓导入，绝不导入 `WORKSPACE_ROOT` 根目录。
3. **Shared Paths 写穿禁令（🔴 红线）**：
   - `C:\uv_envs\` 与系统环境变量在所有 Worktree 中天然共享，无需复制；
   - 仅允许把只读轻配置（如 `.env`、本地配置）加入 Shared Paths / `.worktreeinclude`；**严禁将可写的 `data/` 或 `outputs/` 设为共享目录**（Windows 下走 NTFS Junction，多分支并发写会直接写穿主仓）。
4. **常用推荐设置**：终端选 `pwsh.exe`；开启「已合并的工作区」自动清理并保留「存在未提交改动时保留」；开启「在其他终端中使用 `orca`」打通命令行联动；纯 Python / 文档仓若新建 Worktree 误触发 `pnpm install`，在项目钩子设置里清空默认 `setup` 即可。

---

## 五、Orca ↔ DSH（CLI / ACP / Desktop）Profile 隔离联动

`dsh cli`、`dsh acp`（`dsh --profile acp`）与 `dsh desktop`（独占 `desktop` profile）共享 `%USERPROFILE%\.dsh\` 底座（模型、凭证、Skills），但通过独立 Profile 严格隔离会话态：

- **正向联动（在 Orca 内调用 DSH）**：聊天模式默认拉起 `dsh --profile acp`，自动复用凭证与 Skills 且只在当前 Worktree 工作，**不污染 DSH Desktop 历史会话**。
- **反向联动（在 DSH Desktop / 其他客户端内指挥 Orca）**：在 Orca 运行且已开启 `orca` CLI 时，通过 `~/.agents/skills/` 中的 `orca-cli` / `orchestration` 技能可实现跨 Agent 交叉 Code Review、方案拆解并行派工、任务交接与内置浏览器验收（可用 `orca status` 核对就绪态）。
- **Orca Worker 完工证据闭环**：所有由 Orca 派发的子 Agent（worker）在收工交卷时，必须提交 **3~5 行可核验的完工证据闭环**（至少涵盖：改动文件与分支/提交号、实跑命令与通过结果、未处理边界或遗留风险），供主 Agent 或人工在 SourceGit 中复核合流，严禁只报“已完成”无证据闭环。
- **多客户端工作区绑定与移除语义差异**：
  - **AGY（Antigravity）**：强绑定项目物理路径，**侧边栏移出工作区会连带永久删除该项目的历史对话与 `brain/` 数据**；历史旧绑定与切换主力后的 `workspace_hub` 一律**只冻不删**；GUI 绑定必须落到项目或 `workspace_hub` 根目录，绝不嵌套绑定 `plugins/` 子目录。
  - **DSH Desktop**：通过 `~/.dsh/storages/workspace.json` 记录工作区映射（独立 `desktop` profile），移除或改名目标目录会导致会话映射断链，改动物理路径前须先跑 `--who-uses`；且全区禁开仓内 `.agents/worktrees/`。
  - **CLI Agent（Codex / OpenCode / Pi 等）**：无持久侧栏工作区强绑定，以启动时的当前工作目录（CWD）作为上下文边界；启动位置必须是具体项目根目录或 `workspace_hub` 根目录，**绝不从 `WORKSPACE_ROOT` 根目录启动**，对 `workspace_hub` 默认遵循 [AGENTS.md](../../AGENTS.md) 的只读与单主力写权约定。

---

## 六、3 秒选工具速查

| 当前任务 | 推荐组合 |
|---|---|
| 分析排查、方案设计、文档整理或无 `.git` 目录 | **AGY / DSH**（单开具体项目目录） |
| 单分支日常改代码/笔记，改完审 Diff、核查脱敏并提交 | **AGY / DSH + SourceGit** |
| 同一代码仓并行多任务或高风险重构隔离 | **Orca（Worktree）+ SourceGit** |
| 中大型工程（定 Spec → 多 Agent 并行 → 严审合流 & PR） | **AGY / DSH → Orca → SourceGit + `gh`** |
