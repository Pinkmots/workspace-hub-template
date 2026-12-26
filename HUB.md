# `workspace_hub` · 总驾驶舱（HUB.md）

> **最后更新**：2026-12-26（v3.4 纯净模板基线）  
> **首次上手**：L1/L2/L3 渐进地图与 AI 启动 Prompt 见 [README.md](./README.md)；完整部署与排障见 [USAGE_GUIDE.md](./USAGE_GUIDE.md)。  
> **多机拉取提醒**：如已启用 `ops/` 脚本，拉取更新后可在主工作树重跑 `pwsh -File ops/deploy.ps1`（如已启用进阶项，附加 `-EnableGitGuard` / `-EnablePlugin` 并刷新 AGY MCP Server）。

> [!CAUTION]
> **三条脚本拦不住的高危底线（操作前必看）**：
> 1. **AI/IDE 侧边栏防删对话**：部分客户端（如 Antigravity）在侧边栏移出工作区会**连带永久删除**该项目全部历史对话与本地上下文；历史旧绑定只冻不删，绝不批量清理。
> 2. **永远单开具体项目目录**：在任意 IDE / AI 客户端中只打开单个具体项目目录，**绝不整盘打开 `WORKSPACE_ROOT`（如 `D:\Workspace\`）**。
> 3. **删改任意目录前先反查绑定**：删除或重命名工作区目录（含未登记目录）前，先核查未提交改动与工具绑定（Windows 下运行 `py -3 -B ops/check_workspace.py --who-uses <路径|id>`）。

> **定位**：个人工作区总入口（导航仪 + 调度台 + 安全保险丝），100% 脱敏。

---

## 一、四域一屏（1 Hub + 3 自治域）

| 域 | 目录 / `domain` | 管什么 | 入口 | 当前一句话 |
|---|---|---|---|---|
| **Hub · 总控** | `hub` | 登记表、通用落位规则、WIP 1+1、决策表与待办（及可选 `ops/` / `plugins/`） | 本页 + [README.md](./README.md) | 纯净模板已就绪，按 [README.md](./README.md) 的 L1/L2 Prompt 或 [USAGE_GUIDE.md](./USAGE_GUIDE.md) 登记首批项目 |
| **施工域** | `queue` | 全工作区新建与大改工作项队列、验收与毕业标准 | [queue/QUEUE.md](./queue/QUEUE.md) | 尚未登记在建工作项（按需在 `queue/QUEUE.md` 登记） |
| **在用域** | `active` | 有可用版本的活跃项目例行节奏、轻量小修清单与 `queue ↔ active` 流转记录 | [active/BOARD.md](./active/BOARD.md) | 尚未登记在用项目（按需在 `registry/projects.yaml` 登记） |
| **基建域**（L3 可选） | `infra` | 工作区目录落位参考规范、空间统计、多机快照与可选 `git_guard` 安全护栏 | [infra/README.md](./infra/README.md) | 新手起步可先忽略；按需参阅通用规范或显式启用 `-EnableGitGuard` |

**唯一真相源**：活跃项目清单与归属只看 [registry/projects.yaml](./registry/projects.yaml)（`domain: hub | queue | active`）；分区定义、落位模板与安全策略只看 [registry/placement.json](./registry/placement.json)。Markdown 文档均**不手抄项目列表**。

---

## 二、WIP = 1 + 1 驾驶舱

> **纪律**：同时只推进 1 条工作主线（Now）+ 最多 1 条个人低耦合侧线，其余全部停泊。工作项明细见 [queue/QUEUE.md](./queue/QUEUE.md)。

- **Now（工作主线）**：待填写（把你当前最重要的一件事写在这里）
- **Next**：待填写
- **Parked**：暂无
- **侧线（个人）**：暂无

---

## 三、跨项目决策表

| 日期 | 议题 | 状态 | 结论 |
|---|---|---|---|
| 2026-12-26 | 初始化个人 `workspace_hub` v3.4 治理基线 | ✅ 已定案 | 采用 L1 空间导航 + L2 WIP 1+1 轻默认起步（`registry/` + `HUB/QUEUE/BOARD`）；`infra/` 护栏、跨机快照与 `plugins/` 导航面板按需显式 Opt-in |

---

## 四、跨机 / 跨项目待办总表

> 全工作区唯一的跨机待办表，完成后直接打勾。

- [ ] **确认仓库为 Private（私有）**：如托管在 GitHub，确认本仓可见性为私有
- [ ] **完成 L1 目录映射与首批项目登记**：用 [README.md](./README.md) 中的 L1 Prompt 让 AI 映射 `registry/placement.json` 并登记首批活跃项目到 [registry/projects.yaml](./registry/projects.yaml)（只登记项目级目录，不建空壳）
- [ ] **粘贴用户级全局指令指针**：将 [README.md](./README.md) 中的 3 行指针贴入你的主力 AI 全局指令文件
- [ ] **（Windows 可选）轻部署与体检**：运行 `pwsh -File ops/deploy.ps1 -WorkspaceRoot "<你的工作区路径>"` 与 `py -3 -B ops/check_workspace.py` 验证 0 ERROR
- [ ] **（多机 / 进阶按需）开启 L3 能力**：多机同步时传入 `-MachineId <短名>` 并生成快照；审阅裁剪后再按需开启 `-EnableGitGuard` / `-EnablePlugin`

---

## 五、维护规则

- **工作项变化** → 先改 [queue/QUEUE.md](./queue/QUEUE.md)，再同步本页 §二；
- **项目流转（`queue ↔ active`）** → 改 [registry/projects.yaml](./registry/projects.yaml) 的 `domain` 字段 1 行 + 在 [active/BOARD.md](./active/BOARD.md) §三记 1 行；
- **停用清理** → 先核查未提交改动与工具绑定（Windows 下跑 `py -3 -B ops/check_workspace.py --who-uses <路径|id>`），再按需移入冷存区或删除，并从 `registry/projects.yaml` 移除对应条目。
