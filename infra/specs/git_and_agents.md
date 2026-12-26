# Git、SourceGit、Orca 与多 Agent 安全协同指南（`git_and_agents.md`）

> **定位**：多端通用的 Git 安全边界、防泄露/防误推护栏、常见 Git/并行工具（SourceGit 便携版、Orca Worktree）的推荐处理方式，以及多 AI 客户端协同写权边界。  
> **配套阅读**：[workspace_layout.md](./workspace_layout.md) · [dev_and_software.md](./dev_and_software.md) · [git_guard/README.md](../git_guard/README.md)

---

## 一、推荐工具栈分工（按需选用，互不冲突）

| 工具 | 核心定位 | 推荐职责 | 边界 |
|---|---|---|---|
| **Git for Windows** | 底层版本引擎 | 版本管理与 `git worktree` 唯一底座 | 全局挂载 `core.excludesfile` 与 `core.hooksPath` |
| **GitHub CLI (`gh`)** | GitHub 命令行与鉴权桥 | 托管 HTTPS 凭据、建仓、PR / Issue / Actions 查询 | 对外写操作（公开建仓、`push`、`pr merge`）须人工确认 |
| **SourceGit**（绿色便携版，可选） | Git 图形总控台 & **终审质检员** | 看分支拓扑、逐块审 AI Diff、精准暂存、Commit / Push / Merge / 查 Worktree | 便携配置留 `<App_Data>\Portable_Tools\SourceGit\data\`，不放系统盘 |
| **Orca**（可选） | **多 Agent 并行车间** | 仅面向独立 `.git` 仓，通过 Worktree 隔离目录并行调度多个 CLI Agent | 不管理无 `.git` 的纯文档目录 |
| **主力 AI 客户端**（AGY / DSH / Claude Code / Codex 等） | **单线开发与方案工作台** | 方案设计、分析排查、单线编码与文档整理 | 不在同一目录多端并发写同一批文件；`workspace_hub` 遵循单主力写权声明 |

---

## 二、安全与同步硬护栏（全端必守）

1. **凭据先于版本控制，严禁打印明文密钥**：
   - 任何目录执行 `git init`、首次提交或对外打包前，先完成**值级密钥清零**（检查 `.env`、配置文件、Notebook 输出与硬编码常量）；
   - **严禁在终端、日志、截图或报告中打印真实密钥或 Token 值**（卫士输出一律脱敏为 `[REDACTED]`）。
2. **严禁网盘 / Syncthing 直接同步活跃 `.git` 仓库**：
   - 托管远端仓（`sync: github`）一律走标准 `git pull / push`；
   - 纯本地仓（`sync: local_git`）跨机同步只走受控离线 **`git clone --bare` 中转仓**或 **`git bundle`**，**严禁把活跃 `.git` 工作区放进网盘或实时文件同步工具**（极易导致索引与对象库损坏）。
3. **全局 Git 防泄露 + 防误推双层钩子**：
   - 由 [git_guard/](../git_guard/README.md) 通过 `ops/deploy.ps1 -EnableGitGuard` 按需显式部署至 `~/.config/git/`：
     - `ignore`（`core.excludesfile`）：兜底拦截 `**/data/*`（放行 `!**/data/schema.md`）、大体积表格/权重/二进制与凭据文件；
     - `pre-commit`：提交前拦截密钥、大文件、禁传后缀与本机私有敏感模式（`~/.config/git/local_patterns.json`）；
     - `pre-push`：推送前按 `registry/projects.yaml` 校验远端边界（工作区内及仓外 `hub` 本体仅精确匹配 `sync: github` 或命中本机 `allowed_push_hosts` 放行外网远端；统一使用 `--git-common-dir` 防止 Worktree 绕过，异常 Fail-Closed）。
   - 仓内自定义 `core.hooksPath` 会覆盖全局钩子，`ops/check_workspace.py` 会巡检全工作区本地 `core.hooksPath` 覆盖与全部 `remote / pushurl`。
4. **Worktree 公私分流与隔离边界铁律**：
   - 个人开发仓的并行 Worktree 统一放开发分区下的 **`_worktrees\`**（默认 `WORKSPACE_ROOT\20_Dev\_worktrees\`）；
   - 工作敏感区业务仓如接入 Worktree 并行，必须单独隔离至工作区外的 **`<App_Data>\_scratch\worktrees_work\`**；
   - **严禁将任何 `git worktree` 放进临时缓冲区（默认 `00_Inbox\`）**（防止月底清收件箱时误删代码工作树）；
   - **全工作区禁用客户端内置仓内工作树（如 `.agents/worktrees/`）**：仓内嵌套 `.git` 工作树会触发未登记 `.git` 告警并污染仓根索引，并行开发一律改用外置目录的 Orca 或原生 `git worktree`；
   - **Worktree 非代码隔离边界**：`git worktree` 仅隔离分支代码树，**不隔离宿主机全局状态**（`local.json`、`~/.config/git/`、AGY 全局插件与 `$PROFILE`）。因此**未合入主分支的 Worktree 内严禁运行 `ops/deploy.ps1`**。

---

## 三、Git 底座、`gh` 与 SourceGit 便携推荐配置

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

### 3.3 SourceGit 全便携推荐用法（可选）
1. **开启全便携模式**：将 SourceGit 绿色包解压到 `<App_Data>\Portable_Tools\SourceGit\`，并在其下新建空目录 **`data\`**——SourceGit 检测到同级 `data\` 即自动切换为全便携模式，配置留存数据盘、重装系统零丢失（`ops/deploy.ps1` 与 `--who-uses` 会自动探测该路径）。
2. **分组与 Worktree 审查**：左侧按业务/个人区建虚拟分组，仅拖入独立 `.git` 仓；审查某个并行 Worktree 的 Diff 时，在左侧「工作树（Worktrees）」双击对应条目新开标签页即可。

---

## 四、Orca 并行 Worktree 推荐配置与避坑红线（可选）

若使用 [Orca](https://github.com/stablyai/orca)（`winget install -e --id StablyAI.Orca`）调度多 Agent 并行开发，推荐遵循 4 条护栏：

1. **安装与权限降权**：装到系统盘默认路径（严禁装进 `WORKSPACE_ROOT`）；装完第一时间在 **设置 → 智能体 → 权限** 将终端改为「各智能体自己的设置」、新聊天改为「询问」，避免未确认的破坏性命令。
2. **工作树公私分流**：全局工作区文件夹指向开发分区下的 `_worktrees`（默认 `WORKSPACE_ROOT\20_Dev\_worktrees`）并按项目分子目录；工作敏感仓在项目级设置中单独覆写到工作区外的 `<App_Data>\_scratch\worktrees_work`；仅导入独立 `.git` 仓，绝不导入 `WORKSPACE_ROOT` 根目录。
3. **Shared Paths 写穿禁令**：仅允许将只读轻配置（如 `.env`）加入 Shared Paths / `.worktreeinclude`；**严禁将可写的 `data/` 或 `outputs/` 设为共享目录**（Windows 下走 NTFS Junction，多分支并发写会直接写穿主仓）。
4. **Worker 完工证据闭环**：由 Orca 派发的子 Agent（worker）收工交卷时，建议要求输出 **3~5 行可核验的完工证据**（改动文件与分支/提交号、实跑命令与通过结果、遗留边界），再由主 Agent 或人工在 SourceGit 复核合流。

---

## 五、多客户端工作区绑定与移除语义差异

- **AGY（Antigravity）**：强绑定项目物理路径，**侧边栏移出工作区会连带永久删除该项目的历史对话与 `brain/` 数据**；历史旧绑定与切换主力后的 `workspace_hub` 一律**只冻不删**；GUI 绑定落到具体项目或 `workspace_hub` 根目录，不嵌套绑定 `plugins/` 子目录。
- **DSH Desktop（如使用）**：通过 `~/.dsh/storages/workspace.json` 记录工作区映射，移动或改名目标目录前须先跑 `--who-uses` 防会话断链；如与 Orca 联动，在 Orca 内通过独立 Profile（如 `acp`）与桌面端隔离会话；全区禁开仓内 `.agents/worktrees/`。
- **CLI Agent（Claude Code / Codex / OpenCode / Pi 等）**：无持久侧栏强绑定，以启动目录（CWD）为上下文边界；必须在具体项目根目录或 `workspace_hub` 根目录启动，**绝不从 `WORKSPACE_ROOT` 根目录启动**，对 `workspace_hub` 默认遵循 [AGENTS.md](../../AGENTS.md) 的只读与单主力写权约定。

---

## 六、3 秒选工具速查

| 当前任务 | 推荐组合 |
|---|---|
| 分析排查、方案设计、文档整理或无 `.git` 目录 | **主力 AI 客户端**（单开具体项目目录） |
| 单分支日常改代码/笔记，改完审 Diff、核查脱敏并提交 | **主力 AI 客户端 + SourceGit**（或原生 Git） |
| 同一代码仓并行多任务或高风险重构隔离 | **Orca（或原生 `git worktree`）+ SourceGit** |
| 中大型工程（定 Spec → 并行实现 → 严审合流 & PR） | **主力 AI → Orca / Worktree → SourceGit + `gh`** |
