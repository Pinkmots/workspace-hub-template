# `workspace_hub` · 个人工作区管理系统（纯净模板 · v3.4）

> [!CAUTION]
> **建仓必读**：点击 `Use this template` 或下载 ZIP 建立你的个人工作区总控仓时，**务必将个人仓库设为 `Private`（私有）**，不要将个人项目清单、工作看板或设备快照公开暴露。

> **一句话定位**：用极简纯文本真相源 + 可选轻量脚本，给你的个人电脑和 AI 助手装上「**导航仪 + 调度台 + 安全保险丝**」。只管目录落位、项目索引与工作排程，**完全不干涉具体项目内部的技术栈与规范**。

---

## 一、按需渐进：L1 / L2 / L3 三档地图

**90% 的日常使用只需要 L1 + L2**，你可以**完全忽略 `infra/` 和 `plugins/` 两个进阶目录**，待真正有痛点时再按需打开：

| 档位 | 解决什么问题 | 只看哪些文件 | 适用范围 |
|---|---|---|---|
| **L1 · 空间导航**（立即可用） | 查“某项目/文件在哪” + 判“新东西放哪” + 零搬家梳理目录骨架 | `registry/projects.yaml`、`registry/placement.json`、`AGENTS.md` | **全平台、全 AI 通用**（纯文本，零脚本依赖） |
| **L2 · 任务统筹**（推荐开启） | WIP 1+1 防多线烂尾、区分施工中（`queue`）与在用稳定（`active`） | `HUB.md`、`queue/QUEUE.md`、`active/BOARD.md` | **全平台、全 AI 通用**（纯 Markdown） |
| **L3 · 进阶护栏与面板**（按需自选） | `goto` 快捷跳转、删改前 `--who-uses` 反查、全局防泄露 Git 钩子、跨机快照、AGY 可视化面板 | `ops/`、`infra/`、`plugins/` | **可选启用**（脚本与部署在 Windows + PowerShell 7 验证） |

> **关键认知**：`registry/projects.yaml` **只登记项目级目录，绝不维护成零散文件清单**。找具体文件时，让 AI 先查 `projects.yaml` 定位项目目录，再到该目录内即时搜索。

---

## 二、30 秒起步：3 段复制即用 AI 启动 Prompt + 全局指针

### 1) L1 启动 Prompt（零搬家目录映射 + 查在哪 + 判放哪）
> 请读取本仓的 `AGENTS.md`、`registry/placement.json` 和 `registry/projects.yaml`。我的工作区根目录在 `<你的路径>`，现有顶层目录如下：`[...]`。请先不要移动我现有文件，帮我把现有目录映射为 `placement.json` 的分区与落位规则，并把当前活跃项目登记进 `projects.yaml`（只登记项目级目录，绝不登记零散文件；默认 `sync: manual`）。以后我问你“某项目/文件在哪”时，先查 `projects.yaml` 定位目录再在目录内检索；问你“新东西放哪”时，按 `placement.json` 给精确路径。

### 2) L2 开启 Prompt（任务统筹 + WIP 1+1）
> 我现在要开启 L2 任务统筹。请读取 `registry/projects.yaml`、`HUB.md`、`queue/QUEUE.md` 和 `active/BOARD.md`，帮我把当前活跃项目区分成施工中（`queue`）和在用稳定（`active`），梳理出当前唯一工作主线（`Now`）、下一顺位（`Next`）和暂缓项（`Parked`）。之后我问“明天该推进什么”时，基于这几份看板给优先级建议。

### 3) L3 扩展 Prompt（按个人环境自选护栏 / 多机同步 / 面板）
> 我现在想按需开启 L3 高级功能（Git 防护 / 多台电脑对齐 / 导航面板）。我的系统是 `<Windows/macOS/Linux>`，设备有 `<几台>`，Git 习惯是 `<描述>`。请先读取 `infra/git_guard/README.md` 与 `USAGE_GUIDE.md`，判断我是直接按需启用本仓现成脚本（并按我技术栈裁剪 `.csv` / `data/` 规则），还是按同样思路为我生成更贴合本机的轻量脚本。

### 4) 强烈推荐：用户级全局指令指针片段（解决单开项目目录找不到 hub）
日常工作一律单开具体项目目录，AI 默认看不到本仓的 `AGENTS.md`。将下面 3 行贴入你的用户级全局指令文件（`~/.claude/CLAUDE.md`、`~/.gemini/GEMINI.md` 或 `~/.codex/AGENTS.md`），即可在任意项目会话中随时向 AI 查项目、问落位：

```markdown
我的个人工作区索引位于 `<你的 workspace_hub 绝对路径>/registry/`。
当我在任意项目目录中询问“某项目/某类文件在哪里”时，先读 `projects.yaml` 定位项目目录再定向检索；
询问“新项目/新文件该放哪里”时，按 `placement.json` 的分区与落位规则回答。
```

---

## 三、Windows 可选轻部署（1 分钟启用 `goto` 与纯只读体检）

如果你使用 Windows + PowerShell 7 + Python 3.8+，可以按需运行默认轻部署（**仅写仓外指针 `~/.config/workspace-hub/local.json` 与 PowerShell `goto` 挂载，不接管全局 Git 钩子、不安装插件、单机无需配置 `machine_id`**）：

```powershell
# 1. 轻默认部署（零侵入，不依赖 gitleaks 或特定 IDE）
pwsh -File ops/deploy.ps1 -WorkspaceRoot "D:\Workspace"

# 2. 纯只读体检（离线 ZIP 0 ERROR 0 WARN；GitHub 克隆 0 ERROR 1 引导 WARN；未启用项自动 SKIP）
py -3 -B ops/check_workspace.py
```

需要进阶能力时再显式 Opt-in（完整步骤与排障见 [USAGE_GUIDE.md](./USAGE_GUIDE.md)）：
```powershell
# 多机同步 + 全局 Git 防护 + AGY/DSH 导航面板（按需组合开关）
pwsh -File ops/deploy.ps1 -MachineId home -WorkspaceRoot "D:\Workspace" -EnableGitGuard -EnablePlugin
```

---

## 四、目录结构与快速入口

```text
workspace_hub/
├── README.md                  # 本文件（L1/L2/L3 入口、AI 启动 Prompt 与全局指针）
├── USAGE_GUIDE.md             # 完整操作手册（3 条起步路径、轻部署/进阶开关、自定义分区、排障）
├── AGENTS.md                  # 本仓通用治理边界、脱敏底线与防误删守门规则
├── HUB.md                     # 【L2】总驾驶舱（高危警示、WIP 1+1、跨项目决策表、待办）
├── registry/                  # 【L1 · 单一真相源】projects.yaml（项目索引）+ placement.json（分区与落位）
├── queue/                     # 【L2 · 施工域】QUEUE.md（新建与大改队列、验收与毕业标准）
├── active/                    # 【L2 · 在用域】BOARD.md（常态节奏、小修清单、流转记录）
├── ops/                       # 【L3 · 可选脚本】deploy.ps1 / check_workspace.py / goto.ps1 / selftest_sandbox.py
├── infra/                     # 【L3 · 可选基建，新手可忽略】通用参考规范、git_guard 模板、跨机快照、REVIEW.md
└── plugins/                   # 【L3 · 可选插件，新手可忽略】workspace-navigator（AGY 面板 + 手动 Skill）
```

| 你想做什么 | 直接打开 |
|---|---|
| **完整上手、自定义分区、仓外 `hub` 部署与排障** | [USAGE_GUIDE.md](./USAGE_GUIDE.md) |
| **总驾驶舱**（高危底线 / WIP 1+1 / 决策表 / 待办） | [HUB.md](./HUB.md) |
| **项目索引 / 分区落位规则** | [registry/projects.yaml](./registry/projects.yaml) · [registry/placement.json](./registry/placement.json) |
| **施工队列 / 在用节奏** | [queue/QUEUE.md](./queue/QUEUE.md) · [active/BOARD.md](./active/BOARD.md) |
| **进阶参考规范、全局 `git_guard` 与导航插件** | [infra/README.md](./infra/README.md) · [infra/git_guard/README.md](./infra/git_guard/README.md) · [plugins/workspace-navigator/README.md](./plugins/workspace-navigator/README.md) |

---

## 五、平台说明、`git_guard` 适用口径与静态冻结声明

- **平台口径**：L1/L2 纯文本体系（`registry/`、`AGENTS.md`、`HUB.md`、`queue/`、`active/`）**全平台、全 AI 通用**；`ops/` 自动化脚本仅在 **Windows + PowerShell 7 + Python 3.8+** 环境验证。
- **`infra/git_guard/` 适用口径**：内置的全局 Git 钩子是面向**严苛风控 / 数据科学场景**的参考实现——默认硬拦截 `.csv` 及任意路径下的 `**/data/*` 目录（可能误拦普通 Web/后端项目的 `src/data/*.py` 等文件）。在通过 `-EnableGitGuard` 启用前，请务必先审阅 [infra/git_guard/README.md](./infra/git_guard/README.md)，按自身技术栈裁剪 `FORBIDDEN_EXTS` 与 `_is_blocked_data_path`。
- **静态冻结声明（Fork & Own）**：本模板自 **`v3.4.0`** 起**永久静态冻结**，定位为开箱即用的个人工作区起手骨架。基于本模板克隆或下载后即归你自主拥有与演进（**Fork & Own**），**不提供后续功能更新、上游同步机制或安全组件维护承诺**。历史满配旧基线留存于 `v3.2-full-final` tag 供参考。
