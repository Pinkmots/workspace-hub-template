# `workspace_hub` · 总驾驶舱（HUB.md）

> **最后更新**：2026-12-24（全新纯净模板基线）  
> **首次上手**：完整部署与操作流程请看 [USAGE_GUIDE.md](./USAGE_GUIDE.md) 与 [INIT.md](./INIT.md)。  
> **他机拉取必做**：其他机器拉取更新后，须**第一时间在主工作树运行 `pwsh -File ops/deploy.ps1` 并刷新 AGY MCP Server**。

> [!CAUTION]
> **三条脚本拦不住的高危底线（操作前必看）**：
> 1. **AGY 侧边栏防删对话**：在 Antigravity 侧边栏移出工作区会**连带永久删除**该项目全部历史对话与 `brain/`；历史旧绑定只冻不删，绝不批量清理。
> 2. **永远单开具体项目目录**：在任意 IDE / AI 客户端中只打开单个具体项目目录，**绝不整盘打开 `WORKSPACE_ROOT`（如 `D:\Workspace\`）**。
> 3. **删改任意目录前先反查绑定**：删除或重命名工作区目录（含未登记目录）前，先跑 `py -3 -B ops/check_workspace.py --who-uses <路径|id>` 核查本机与跨机工具绑定及未提交改动。

> **定位**：个人多端工作区总入口（导航仪 + 调度台 + 安全保险丝），100% 脱敏。

---

## 一、四域一屏（1 Hub + 3 自治域）

| 域 | 目录 / `domain` | 管什么 | 入口 | 当前一句话 |
|---|---|---|---|---|
| **Hub · 总控** | `hub` | 登记表、通用落位规则、导航插件、`ops/` 引擎、WIP 1+1、跨机待办 | 本页 + [README.md](./README.md) | 纯净模板已就绪，按 [USAGE_GUIDE.md](./USAGE_GUIDE.md) 完成首次部署与项目登记 |
| **施工域** | `queue` | 全工作区新建与大改工作项队列、验收与毕业标准 | [queue/QUEUE.md](./queue/QUEUE.md) | 尚未登记在建工作项（按需在 `queue/QUEUE.md` 登记） |
| **在用域** | `active` | 有可用版本的活跃项目例行节奏、轻量小修清单与 `queue ↔ active` 流转记录 | [active/BOARD.md](./active/BOARD.md) | 尚未登记在用项目（按需在 `registry/projects.yaml` 登记） |
| **基建域** | `infra` | 工作区目录落位规范、空间统计汇总、多机环境与全局 `git_guard` 安全护栏 | [infra/README.md](./infra/README.md) | 3 份去耦合通用规范 + 全局 `pre-commit`/`pre-push` + 跨机绑定/空间快照 |

**唯一真相源**：活跃项目清单与归属只看 [registry/projects.yaml](./registry/projects.yaml)（`domain: hub | queue | active`）；分区定义、落位模板与安全策略只看 [registry/placement.json](./registry/placement.json)。Markdown 文档均**不手抄项目列表**。

---

## 二、WIP = 1 + 1 驾驶舱

> **纪律**：同时只推进 1 条工作主线（Now）+ 最多 1 条个人低耦合侧线，其余全部停泊。工作项明细见 [queue/QUEUE.md](./queue/QUEUE.md)。

- **Now（工作主线）**：待填写（完成本机 `ops/deploy.ps1` 部署并登记你的首个活跃项目）
- **Next**：待填写
- **Parked**：暂无
- **侧线（个人）**：暂无

---

## 三、跨项目决策表

| 日期 | 议题 | 状态 | 结论 |
|---|---|---|---|
| 2026-12-24 | 初始化个人 `workspace_hub` v3.2 治理基线 | ✅ 已定案 | 启用 1 Hub + 3 底座 + 3 自治域、单主力写权声明（默认 `AGY`，可在 `AGENTS.md` 改 1 行切换）、动态分区（`placement.json` v2）与双层全局 `git_guard` 安全护栏 |

---

## 四、跨机 / 跨项目待办总表

> 全工作区唯一的跨机待办表，完成后直接打勾。

- [ ] **首台主机初始化**：运行 `pwsh -File ops/deploy.ps1 -MachineId home -WorkspaceRoot "<你的工作区路径>"` → 如用 AGY 则重启 `workspace-navigator` MCP Server → 运行 `py -3 -B ops/check_workspace.py` 验证全绿
- [ ] **登记首批活跃项目**：按真实活跃度将项目写入 [registry/projects.yaml](./registry/projects.yaml)（坚持零空壳，不预建目录）
- [ ] **生成首份本机快照**：运行 `py -3 -B ops/check_workspace.py --update-snapshots` 与 `--stats --update-snapshots`
- [ ] **绑定私有远端仓库**：在 GitHub 创建**私有仓库**后执行 `git remote add origin <你的私有仓 URL>` 并推送

---

## 五、维护规则

- **工作项变化** → 先改 [queue/QUEUE.md](./queue/QUEUE.md)，再同步本页 §二；
- **项目流转（`queue ↔ active`）** → 改 [registry/projects.yaml](./registry/projects.yaml) 的 `domain` 字段 1 行 + 在 [active/BOARD.md](./active/BOARD.md) §三记 1 行；
- **停用清理** → 先跑 `py -3 -B ops/check_workspace.py --who-uses <路径|id>` 确认无跨机绑定后，再按需物理移入冷存区或删除，并从 `registry/projects.yaml` 移除对应条目。
