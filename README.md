# `workspace_hub` · 个人工作区管理系统（纯净模板 · v3.2）

> [!IMPORTANT]
> **首次上手必读**：完整部署、ZIP / GitHub Template 双出口上手、自定义分区与排障流程请直接打开 **[USAGE_GUIDE.md](./USAGE_GUIDE.md)**（快速索引见 [INIT.md](./INIT.md)）。  
> **多端部署 / 升级必做**：拉取更新或首次接管工作区后，**务必在主工作树根目录运行 `pwsh -File ops/deploy.ps1`**，随后刷新 / 重启 AGY MCP Server（如使用 AGY）。

> **定位**：个人多端通用工作区治理总控仓（「导航仪 + 调度台 + 安全保险丝」），采用「**一机开发、多端部署**」的 N 机平等架构，零第三方 Python 依赖、支持 v2 动态自定义分区与任意/工作区外 `hub` 克隆部署。强烈建议将你基于本模板建立的个人实例托管为**个人私有（Private）GitHub 仓库**。

---

## 目录结构（1 Hub + 3 底座 + 3 自治域）

```text
workspace_hub/
├── README.md                          # 本文件（仓定位、4 域地图与快速入口）
├── USAGE_GUIDE.md                     # 【首选阅读】完整使用与操作说明（ZIP / Template 上手、部署、自定义分区与排障）
├── INIT.md                            # 3 条起步路径、仓外 hub 边界与 v1->v2 升级速查
├── AGENTS.md                          # 本仓治理边界、单主力写权声明、脱敏边界与复盘触发说明
├── HUB.md                             # 【Hub】总驾驶舱（高危警示、4 域一屏、WIP 1+1、决策表、跨机待办）
├── .gitattributes                     # 锁定 infra/git_guard/** 为 LF 行尾
├── .gitignore                         # 保留 !plugins/workspace-navigator/ui/dist/，忽略缓存
├── .aiignore                          # 屏蔽 ui/dist/、infra/playbooks/、infra/machines/snapshots/*.json
│
├── registry/                          # 【底座 1 · 声明式真相源】
│   ├── projects.yaml                  # 纯活项目极简登记表 + 4 域入口
│   └── placement.json                 # v2 动态分区定义（兼容 v1）、{zone:<key>} 落位模板与安全护栏
│
├── ops/                               # 【底座 2 · 自动化引擎与多端一键部署】
│   ├── workspace_lib.py               # 共享零依赖核心库（动态分区、统一 resolve_project_path、跨机绑定与统计）
│   ├── check_workspace.py             # 默认纯只读体检 + --who-uses + --update-snapshots + --stats
│   ├── goto.ps1                       # 快捷跳转（-Domain / 动态 -Zone / -All / -PrintPath + Tab 补全）
│   ├── check_md_links.ps1             # 仓内 Markdown 断链自检
│   ├── deploy.ps1                     # N 机一键部署（支持任意/仓外 hub，写仓外 local.json、装插件/钩子/Profile）
│   └── selftest_sandbox.py            # 全隔离端到端 10 项沙盒自测套件
│
├── plugins/
│   └── workspace-navigator/           # 【底座 3 · 纯薄交互壳】AGY MCP App 面板（预编译即用）+ 共享 SKILL.md
│
├── queue/                             # 【域 1 · 施工域】新建与大改队列、验收与毕业标准
│   └── QUEUE.md
├── active/                            # 【域 2 · 在用域】常态例行节奏、小修清单、queue <-> active 流转记录
│   └── BOARD.md
└── infra/                             # 【域 3 · 基建域】落位规范、空间统计汇总、多机环境与安全护栏
    ├── README.md                      # 基建域轻入口
    ├── REVIEW.md                      # 静态低频防偏复盘档案（手动触发，不自动写入）
    ├── git_guard/                     # 全局防泄露：ignore + pre-commit + pre-push
    ├── specs/                         # 3 份去耦合通用参考规范
    ├── machines/                      # N 机平等：按需生成 snapshots/<machine_id>.{bindings,stats}.json
    └── playbooks/                     # 4 份长期换机/重装应急剧本（.aiignore 屏蔽）
```

---

## 快速入口

| 你想做什么 | 直接打开 |
|---|---|
| **新手首次完整上手（强烈推荐）**（ZIP / Template 选型、部署、自定义分区与排障） | [USAGE_GUIDE.md](./USAGE_GUIDE.md) |
| **快速初始化 / 仓外 hub 部署 / v1→v2 升级** | [INIT.md](./INIT.md) |
| 看**总驾驶舱**（高危警示 / 四域一屏 / WIP 1+1 / 决策表 / 跨机待办） | [HUB.md](./HUB.md) |
| 看**施工域**（新建与大改队列、`queue ↔ active` 毕业与小修边界） | [queue/QUEUE.md](./queue/QUEUE.md) |
| 看**在用域**（例行节奏、轻量小修清单、`queue ↔ active` 流转记录） | [active/BOARD.md](./active/BOARD.md) |
| 看**基建域**（3 份通用参考规范、全局 `git_guard`、多机快照与低频防偏复盘） | [infra/README.md](./infra/README.md) · [infra/REVIEW.md](./infra/REVIEW.md) |
| 查**项目登记表 / 落位规则**、导航插件说明或运维脚本 | [registry/projects.yaml](./registry/projects.yaml) · [registry/placement.json](./registry/placement.json) · [workspace-navigator README](./plugins/workspace-navigator/README.md) · [ops/check_workspace.py](./ops/check_workspace.py) · [ops/goto.ps1](./ops/goto.ps1) · [ops/deploy.ps1](./ops/deploy.ps1) · [ops/check_md_links.ps1](./ops/check_md_links.ps1) |

---

## N 机平等与常用运维命令

- **统一框架层 vs 单机个性层严格隔离**：所有机器共享同一套 `workspace_hub` 框架；支持将 `hub` 克隆至默认位置、工作区内任意子路径或**工作区外独立目录**，各机 `machine_id`、`WORKSPACE_ROOT`、`hub_root`、额外盘符/目录白名单与忽略列表保存在**仓外本地指针** `~/.config/workspace-hub/local.json`（不入 Git、升级绝不覆盖）。
- **日常高频命令**：
  - 纯只读健康体检：`py -3 -B ops/check_workspace.py --strict-dirty`
  - 删/改名任意目录前反查多工具与跨机绑定：`py -3 -B ops/check_workspace.py --who-uses <路径|id>`
  - 显式更新本机脱敏绑定/空间快照：`py -3 -B ops/check_workspace.py --update-snapshots` / `--stats --update-snapshots`
  - 仓内文档断链自检：`pwsh -File ops/check_md_links.ps1`
  - 全隔离沙盒端到端自测：`py -3 -B ops/selftest_sandbox.py`
