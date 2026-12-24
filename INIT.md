# `workspace_hub` 快速初始化与自定义分区指南（`INIT.md`）

> **本仓库为 100% 纯净模板基线**（已预置干净的 `projects.yaml`、驾驶舱与空快照区，无任何原作者业务实例痕迹，开箱即用）。  
> **完整图文操作与双出口（ZIP / GitHub Template）升级指南**请优先阅读：[USAGE_GUIDE.md](./USAGE_GUIDE.md)。

---

## 一、3 条起步路径（按需任选其一）

### 路径 A · 沿用默认 6 大区开箱起步（最快）
保留 [registry/placement.json](./registry/placement.json) 默认 6 区预设（`00_Inbox` / `10_Work` / `20_Dev` / `30_Knowledge` / `40_Env` / `90_Archive`），直接创建你需要的顶层目录并运行部署脚本即可开箱使用。

### 路径 B · 手动自定义分区（v2 动态策略位）
在 [registry/placement.json](./registry/placement.json)（`schema_version: 2`）中按自己的习惯定义 `zones[]`（例如 `Company`、`Code`、`Cold`），为每个区配置 3 个布尔策略位：
- `sensitive`（`true/false`）：是否启用敏感区严检（拦截未登记外网远端与本地 `core.hooksPath` 覆盖；跨机绑定快照对未登记路径自动按 `sanitize_depth` 截断，默认 2 层）。
- `skip_git_scan`（`true/false`）：未登记 `.git` 扫描是否自动跳过该区（如冷存归档区）。
- `public_sanitize`（`true/false`）：全局 `pre-commit` 本地私有规则（`~/.config/git/local_patterns.json`）的默认生效区（注：`workspace_hub` 自身无论位于何处一律启用全部私有规则）。
- 在 `scenarios[].path_template` 中使用 `{zone:<key>}` 引用自定义区键，前端面板与体检会自动展开并校验（若精简/改名了 `zones`，请同步更新或删除引用旧 `{zone:<key>}` 的 `scenarios`）。

### 路径 C · 让 AI 零搬家接管现有工作区
不想挪动或重命名既有文件夹？直接在新会话中把本仓与现有工作区顶层目录清单交给你的主力 AI，让它：
1. 将现有顶层目录映射为 `registry/placement.json` 的 `zones[]`（保留原目录名，零物理搬家）；
2. 将当前活跃项目登记进 `registry/projects.yaml`（只登记活跃项，不建空壳）；
3. 核对 [AGENTS.md](./AGENTS.md) §2 第 4 条的主力治理 AI 声明（默认 `AGY`，按需改 1 行）；
4. 跑完下方部署与体检命令确认 0 ERROR。

---

## 二、任意目录与仓外 `hub` 部署

本引擎通过全链路 `hub_root` 透传与统一路径解析（`resolve_project_path`），原生支持三种存放位置：
- **默认位置**：`<WORKSPACE_ROOT>/40_Env/workspace_ops/workspace_hub`
- **工作区内任意子路径**：如 `<WORKSPACE_ROOT>/Tools/my_hub`
- **工作区外独立目录**：如 `D:\MyHub\workspace_hub` 或 `C:\Users\<you>\workspace_hub`（`ops/deploy.ps1` **绝不拒绝仓外 hub**）

### 一键部署与验收命令
```powershell
# 1. 在 hub 主工作树根目录运行部署（仓外或非 workspace_ops 子目录需显式传入 -WorkspaceRoot）
pwsh -File ops/deploy.ps1 -MachineId home -WorkspaceRoot "D:\Workspace"

# 2. 若使用 AGY：重启 / 刷新 workspace-navigator MCP Server

# 3. 验收（纯只读体检、Markdown 断链与全隔离沙盒自测）
py -3 -B ops/check_workspace.py
pwsh -File ops/check_md_links.ps1
py -3 -B ops/selftest_sandbox.py

# 4. 首次生成本机脱敏快照（仅在配置好短名 machine_id 后手动执行）
py -3 -B ops/check_workspace.py --update-snapshots
py -3 -B ops/check_workspace.py --stats --update-snapshots
```

### 仓外 `hub` 与跨机快照边界
- 仓外 `hub` 在 Python 引擎与 `ops/goto.ps1` 中统一归区为 `other`；`goto -PrintPath hub`、`--who-uses hub`、`--stats`、`pre-push`、`pre-commit` 与面板文档预览全部自动定位到真实 `hub_root`。
- 跨机绑定快照（`infra/machines/snapshots/<machine_id>.bindings.json`）的 `sources.*.paths` **仅保留 `WORKSPACE_ROOT` 内的脱敏相对路径**（绝不泄露工作区外或宿主机绝对路径），同时 `present_projects` 通过 `resolve_project_path` 正常收录仓外在位的 `workspace_hub` / `workspace_navigator`。

---

## 三、既有老用户：从 v1 `placement.json` 平滑升级

- 拉取 v3.2 代码后，旧版 `schema_version: 1`（无 3 个布尔策略位、保留 `git_remote_policy`）仍可零报错运行，仅在 `[1/6]` 输出 1 条温和升级提示（`[WARN]`），默认敏感区/跳过区语义自动兼容回退。
- 择机升级到 v2 只需 4 步：① `schema_version` 改为 `2`；② 为每个区补齐 `sensitive` / `skip_git_scan` / `public_sanitize`；③ 将 `scenarios[].path_template` 首段改写为 `{zone:<key>}`；④ 删除旧的顶层 `git_remote_policy` 对象。
- 升级后切记在主工作树重跑 `pwsh -File ops/deploy.ps1` 同步新版钩子与插件（严禁在未合入的 Linked Worktree 内执行部署）。
