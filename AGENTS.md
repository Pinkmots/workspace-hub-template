# Agent 工作约束与防偏守门员（`workspace_hub`）

> 本文件供所有 AI Agent（Claude Code / Codex / Antigravity / DSH / Cursor 等）在打开 `workspace_hub` 时自动遵循。

## 1. 仓定位与按需必读

本仓是个人工作区的**唯一活跃治理总控仓**，定位为「导航仪 + 调度台 + 安全保险丝」：
- **L1 空间导航**：[registry/projects.yaml](./registry/projects.yaml)（项目级目录索引）与 [registry/placement.json](./registry/placement.json)（分区骨架与落位规则）；
- **L2 任务统筹**：[HUB.md](./HUB.md)（总驾驶舱与 WIP 1+1）、[queue/QUEUE.md](./queue/QUEUE.md)（施工队列）与 [active/BOARD.md](./active/BOARD.md)（在用节奏）；
- **L3 可选进阶**：如已启用 `infra/` 安全护栏、跨机快照或 `plugins/` 导航面板，按需读取 [infra/README.md](./infra/README.md) 与 [infra/REVIEW.md](./infra/REVIEW.md)。

## 2. 执行边界铁律

1. **只管治理、导航与排程，不在本仓会话里写业务项目代码**：具体业务或开发项目一律**单开对应独立项目目录**执行，完工后回来更新本仓状态即可；本仓不干涉具体项目内部的技术栈、行业门禁或业务规范（项目完全自治）。
2. **项目级索引，绝不登记零散文件**：[registry/projects.yaml](./registry/projects.yaml) 只登记活跃项目级目录与归属（`domain: hub / queue / active`），绝不在 Markdown 中手抄项目列表；找具体文件时先查 `projects.yaml` 定位项目目录，再到目录内即时搜索。通用落位规则只看 [registry/placement.json](./registry/placement.json)，不在规范中双抄。
3. **保护只读历史档案**：如有本地冻结老仓或只读归档，请登记至 `registry/placement.json` 的 `ignored_legacy_repos`，**严禁随意删除、重命名或写入新内容**。
4. **写权与启动目录纪律**：建议指定唯一主力治理 AI（默认：`未指定`，按需填写你当前的主力客户端，如 `Claude Code` / `Codex` / `AGY`，并在 `HUB.md` 决策表记 1 行），避免多个客户端并发改写本仓。
   - 任意 IDE / AI 客户端一律在具体项目根目录或 `workspace_hub` 根目录启动，**绝不整盘打开或从 `WORKSPACE_ROOT` 根目录启动**。
   - 如已启用 `ops/deploy.ps1` 多端部署：严禁在未合入的 Linked Git Worktree 内运行 `ops/deploy.ps1`。

## 3. 脱敏边界（3 行人话版）

1. 本仓强烈建议托管于**个人私有（Private）仓库**，但仍**严禁写入任何真实业务库表名、业务 SQL、客户明文数据、账号口令或 API 密钥**。
2. 如已启用跨机快照（`infra/machines/snapshots/`），仅记录 `WORKSPACE_ROOT` 内相对路径与汇总数字，**严禁写入未审核的敏感业务子目录名或真实主机名（如企业资产号 / `DESKTOP-*`）**。
3. 业务明细、行业方法论与本机私有敏感词规则留在各项目本地仓或仓外未跟踪配置（如 `~/.config/git/local_patterns.json`），永不回流本仓。

## 4. 实时防偏拦截（触碰即提醒，获确认后再执行）

1. **拦截「元工作内卷 / 全盘洁癖」**：若花在整理治理外壳或改文档的时间持续超过真实业务与开发产出，须当场提醒收手，优先推进 [HUB.md](./HUB.md) 中的 `Now` 主线。
2. **拦截「文档膨胀与预建空壳」**：坚持 Pilot-First（试点驱动），不预建空壳目录或脱离业务的空头规范；修改或删除本仓 Markdown 后（如使用 Windows + PowerShell 7）运行 `pwsh -File ops/check_md_links.ps1` 确保 0 断链。
3. **死守不可逆防误删底线**：删除或重命名任意工作区目录前，先核查未提交 Git 改动与各 AI/IDE 工具绑定（Windows 脚本已就绪时运行 `py -3 -B ops/check_workspace.py --who-uses <路径|id>`）；部分 AI/IDE 客户端移出工作区会连带永久删除历史对话，旧绑定只冻不删；大范围清理默认先 Dry-Run 或同盘隔离。

## 5. 低频周期防偏复盘（手动触发）

> [infra/REVIEW.md](./infra/REVIEW.md) 为**静态低频手动复盘档案**，日常体检绝不自动写入。

仅当用户明确要求「做一次周期防偏复盘」时执行：
1. 核查实盘状态（Windows 下可运行 `py -3 -B ops/check_workspace.py --strict-dirty` 与 `pwsh -File ops/check_md_links.ps1`）；
2. 逐条对照 [infra/REVIEW.md](./infra/REVIEW.md) §2 六条通用哨兵指标给出客观结论；
3. 将本次复盘结论追加写入 [infra/REVIEW.md](./infra/REVIEW.md) §3 记录表（永不覆盖历史）。
