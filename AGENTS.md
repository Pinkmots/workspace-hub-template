# Agent 工作约束与防偏守门员（`workspace_hub`）

> 本文件供所有 AI Agent（Antigravity / Claude Code / Codex / DSH 等）在打开 `workspace_hub` 时自动遵循。

## 1. 仓定位与按需必读

本仓是个人工作区的**唯一活跃治理总控仓（1 Hub + 3 底座 + 3 自治域）**：Hub 总控 + `queue`（施工域）+ `active`（在用域）+ `infra`（基建域）。

介入治理、排程、导航、架构调整或周期复盘前，按需读取：
1. [HUB.md](./HUB.md)（总驾驶舱：不可拦截高危警示、四域一屏、WIP 1+1、无编号决策表与跨机待办）
2. 施工队列看 [queue/QUEUE.md](./queue/QUEUE.md)；在用节奏看 [active/BOARD.md](./active/BOARD.md)；基建与规范入口看 [infra/README.md](./infra/README.md) 与 [infra/REVIEW.md](./infra/REVIEW.md)。

## 2. 执行边界铁律

1. **只管治理、导航与排程，不在本仓会话里写业务项目代码**：具体业务或开发项目一律**单开对应独立项目目录**执行，完工后回来更新本仓状态即可；本仓定位为「导航仪 + 调度台 + 安全保险丝」，不干涉具体项目内部的技术栈、行业门禁或业务规范（项目完全自治）。
2. **只修改 `workspace_hub` 内部，保护只读历史档案**：如有本地冻结老仓或只读归档，请登记至 `registry/placement.json` 的 `ignored_legacy_repos`，**严禁随意删除、重命名或写入新内容**（保护既有历史对话）。
3. **项目归属唯一真相源**：活跃项目路径与归属只看 [registry/projects.yaml](./registry/projects.yaml) 的 `domain` 字段（`hub / queue / active`），绝不在 Markdown 中手抄项目列表；通用落位规则只看 `registry/placement.json`，不在规范中双抄。
4. **多工具写权与红线**：当前主力治理者：**AGY**（全工作区唯一常态写 hub 底层的 AI；换主力或他人复用请改本行，并在 `HUB.md` 决策表记 1 行）。
   - 非主力 Agent（DSH / Codex / OpenCode / Pi / Orca worker 等）默认只读 hub，需改动时先输出「目标文件 + 拟改 Diff + 理由」交主力落盘；获授权改己方宿主插件目录（现役 `plugins/workspace-navigator/` 或未来新增的 `plugins/<host>/`）时须全仓干净 → 只动授权目录 → `git add -- <目录>` 精准暂存 → 不自动 push。
   - GUI 工具一律绑定 hub 根目录（不嵌套绑 `plugins/`）；CLI Agent 在 hub 根或具体项目根启动，绝不从 `WORKSPACE_ROOT` 启动。
   - 全工作区禁用 DSH 内置仓内工作树（`.agents/worktrees/`）；未合入的 worktree 内严禁运行 `ops/deploy.ps1`。
   - AGY 面板的「更新快照」按钮属人工运维操作，不受本条约束。

## 3. 脱敏边界（3 行人话版）

1. 本仓托管于个人私有 GitHub，**严禁写入任何真实业务库表名、业务 SQL、客户明文数据、账号口令或 API 密钥**。
2. 跨机快照（`infra/machines/snapshots/`）仅记录 `WORKSPACE_ROOT` 内相对路径与汇总数字，**严禁写入未审核的敏感业务子目录名或真实主机名（如企业资产号 / `DESKTOP-*`）**。
3. 业务明细、行业方法论与本地私有匹配规则留在各项目本地仓或仓外未跟踪配置（如 `~/.config/git/local_patterns.json`），永不回流本仓。

## 4. 实时防偏拦截（触碰即提醒，获确认后再执行）

1. **拦截「元工作内卷 / 全盘洁癖」**：若花在整理治理外壳/改文档的时间持续超过真实业务与开发产出，须当场提醒收手，优先推进 [HUB.md](./HUB.md) 中的 `Now` 主线。
2. **拦截「文档膨胀与预建空壳」**：坚持 Pilot-First（试点驱动），不预建空壳目录或脱离业务的空头规范；修改或删除本仓 Markdown 后必须运行 `pwsh -File ops/check_md_links.ps1` 确保 0 断链。
3. **死守不可逆防误删底线**：删除或重命名任意工作区目录前必须先跑 `py -3 ops/check_workspace.py --who-uses <路径|id>` 反查本机与跨机多工具绑定；严禁批量移出含历史对话的 AGY 工作区；大范围清理默认先 Dry-Run 或同盘隔离。

## 5. 低频周期防偏复盘（手动触发）

> [infra/REVIEW.md](./infra/REVIEW.md) 为**静态低频手动复盘档案**，日常体检绝不自动写入。

仅当用户明确要求「做一次周期防偏复盘」时执行：
1. 运行 `py -3 ops/check_workspace.py --strict-dirty` 与 `pwsh -File ops/check_md_links.ps1` 核查实盘状态；
2. 逐条对照 [infra/REVIEW.md](./infra/REVIEW.md) §2 六条通用哨兵指标给出客观结论；
3. 将本次复盘结论追加写入 [infra/REVIEW.md](./infra/REVIEW.md) §3 记录表（永不覆盖历史）。
