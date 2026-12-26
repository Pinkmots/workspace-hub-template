---
name: workspace-navigator
description: >-
  Use this skill whenever the user asks where an existing project lives, its
  domain/sync mode/cross-machine presence, where to place a new project, tool,
  plugin, note, or downloaded software under WORKSPACE_ROOT or App_Data, how to
  safely check tool bindings before deleting/renaming a directory, or how to
  open workspaces in Antigravity (AGY) / DeepSeek Harness (DSH) / Orca.
disable-model-invocation: true
---

# Workspace Navigator（多端通用工作区导航与落位薄壳）

当用户询问 **「某项目在哪 / 属于哪个域 / 怎么同步」**、**「新建项目或软件放哪里」** 或 **「删改某目录前有哪些工具绑定」** 时，严禁凭记忆猜测，严格遵循 **「规则与数据分离」** 按需读取单一真相源。

---

## 一、定位本机 `workspace_hub` 与动态读取真相源

1. **解析顺序**：环境变量 `WORKSPACE_HUB_ROOT` / `WORKSPACE_ROOT` → 本机指针 `~/.config/workspace-hub/local.json` → 默认 `D:\Workspace\40_Env\workspace_ops\workspace_hub`。
2. **必读真相源（按问题类型按需读取，永不在本 Skill 硬编码项目清单或落位表）**：
   - **查已有项目**：读取 `registry/projects.yaml`（v3 极简模型：`domain: hub | queue | active`、`sync: github | local_git | manual`、`planned: true`、别名与备注；物理大区由 `path` 首段结合 `placement.json` 动态推导，仓外项归为 `other`）。
   - **查新建/落位规则与高危警示**：读取 `registry/placement.json`（分区与策略位以 `registry/placement.json` 的 `zones` 为准，含 `sensitive` / `skip_git_scan` / `public_sanitize`、`top_alerts`、`scenarios` 的 `{zone:<key>}` 路径模板与 `guardrails`）。
   - **查当前 WIP 1+1 与跨机待办**：读取 `HUB.md`；施工队列看 `queue/QUEUE.md`；在用节奏与 `queue ↔ active` 流转看 `active/BOARD.md`；基建域入口看 `infra/README.md`；初次接管或自定义分区看 `USAGE_GUIDE.md`。
   - **删改任意目录前反查绑定**：运行 `py -3 -B ops/check_workspace.py --who-uses <路径|id>`（支持未登记目录与 Worktree，同时核查本机 4+1 工具与 `infra/machines/snapshots/*.bindings.json` 跨机快照）。
   - **CLI Agent 只读入口与日常运维脚本**：
     - 只读结构化查询：`py -3 -B ops/check_workspace.py --json` / `--who-uses <路径|id> --json` / `--stats --json`
     - 日常快捷跳转与多端部署：`ops/goto.ps1`（`goto <id|alias>` / `-Domain` / `-Zone` / `-All` / `-PrintPath`）、`ops/check_workspace.py`（纯只读体检 / `--strict-dirty` / `--update-snapshots` / `--stats`）、`ops/deploy.ps1`（N 机一键部署，支持任意/仓外 `hub` 目录）。

---

## 二、回答时必提醒的 3 条不可拦截高危底线

1. **AGY 侧边栏防删对话**：移出 AGY 工作区会连带永久删除该项目历史对话与 `brain/`；历史旧绑定只冻不删，绝不批量清理。
2. **永远单开具体项目目录**：在 AGY / DSH / IDE 中只开单个具体项目目录，绝不整盘打开 `WORKSPACE_ROOT`。
3. **删改名前先跑 `--who-uses`**：删除或重命名任意目录（含未登记目录）前先反查本机与跨机绑定；大范围清理先 Dry-Run 或同盘隔离。

---

## 三、标准输出格式（简洁直给，不超过 15 行）

1. **精确路径与归属**：已有项目直接引用 `registry/projects.yaml` 的 `path`、`domain`、`sync` 与 `notes`；新建项目按 `registry/placement.json` 给出计算后的精确路径。
2. **打开方式与快捷命令**：明确单开哪一级目录，以及 `goto <id>` 或 `--who-uses <路径>` 命令。
3. **关键避坑点与下一步**：列出 2~3 条贴合当前场景的护栏（如 `local_git` 禁推外网、Worktree 公私分流、项目内部规范完全自治）并询问是否需要代建最小骨架。

> **深度参考（仅当用户追问细节时按需读取）**：`infra/specs/workspace_layout.md` · `infra/specs/dev_and_software.md` · `infra/specs/git_and_agents.md` · `infra/git_guard/README.md` · `infra/REVIEW.md`。
