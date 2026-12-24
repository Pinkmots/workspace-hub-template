# `infra` · 基建域入口（落位规范 · 空间统计 · 多机安全护栏）

> **定位**：`workspace_hub` 的基础设施域（导航面板点击 `infra` 卡片进入「反查与空间」基建功能区，点击卡片底部链接直达本页）。本域不再收容历史空壳或搬迁台账，精准聚焦三件事：
> 1. **工作区目录落位规范**：项目与外部软件/资产应该放在哪里；
> 2. **跨机空间统计与绑定快照**：按需汇总各区与已登记项目占用，以及跨机多工具绑定基线；
> 3. **多机环境与安全护栏**：全局 Git 防泄露/防误推钩子、通用参考规范与换机灾备剧本。

---

## 一、核心资产导航

| 目录 / 文件 | 用途 |
|---|---|
| [registry/placement.json](../registry/placement.json) | **落位与策略单一真相源**（JSON 零依赖）：6 大区定义、交互式路径生成模板、顶部高危警示、Git 远端防呆策略与只读老仓静态体检豁免 |
| [specs/workspace_layout.md](./specs/workspace_layout.md) | 通用工作区骨架、6 大区物理边界、重素材与两级归档、Dry-Run 清理护栏与标准 `.aiignore` 参考 |
| [specs/dev_and_software.md](./specs/dev_and_software.md) | `uv` / R 编程环境、`UV_CACHE_DIR` 同盘铁律、C 盘瘦身、多 Agent 四层解耦与 6 类软件/资产落位决策树 |
| [specs/git_and_agents.md](./specs/git_and_agents.md) | Git / `gh` / SourceGit 便携部署、Orca 降权与 Worktree 公私分流、Orca ↔ DSH 隔离联动与防误推安全边界 |
| [git_guard/README.md](./git_guard/README.md) | 全局防泄露与防误推模板（`ignore` + `pre-commit` + `pre-push`） |
| [REVIEW.md](./REVIEW.md) | 静态低频架构防偏复盘档案（仅在手动复盘时追加，日常体检不自动写入） |
| [playbooks/README.md](./playbooks/README.md) | 4 份长期换机 / 重装 / 灾备应急剧本（受 `.aiignore` 屏蔽，零日常上下文开销） |
| `machines/` | N 机平等隔离区：按需存放脱敏备忘 `<machine_id>.md` 与显式生成的 `snapshots/<machine_id>.{bindings,stats}.json`（`.aiignore` 屏蔽 JSON） |

---

## 二、多端隔离与常用基建命令

- **仓外本地配置指针（绝不入 Git、升级绝不覆盖单机个性化项）**：
  - `~/.config/workspace-hub/local.json`：记录本机短名 `machine_id`、`workspace_root`、`hub_root`、`extra_roots`、`sourcegit_pref_path`、`ignored_agy_orphans`。
  - `~/.config/git/local_patterns.json`（可选）：存放仅本机私有生效的业务表前缀或远端主机白名单。
- **高频基建命令**：
  - 纯只读健康巡检：`py -3 ops/check_workspace.py --strict-dirty`
  - 删改目录前跨机多工具反查：`py -3 ops/check_workspace.py --who-uses <路径|id>`
  - 显式更新本机绑定快照：`py -3 ops/check_workspace.py --update-snapshots`
  - 按需统计 6 大区与已登记项目体积并更新本机空间快照：`py -3 ops/check_workspace.py --stats --update-snapshots`
  - 仓内文档断链自检：`pwsh -File ops/check_md_links.ps1`
