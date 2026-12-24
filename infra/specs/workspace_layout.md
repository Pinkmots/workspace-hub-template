# 工作区骨架与通用布局规范（`workspace_layout.md`）

> **定位**：面向多端统一主工作区（`WORKSPACE_ROOT`，默认 `D:\Workspace`）的通用物理布局、数据隔离、归档分界与防误读参考规范。  
> **单源约定**：具体新建/落位场景与路径模板统一维护于 `registry/placement.json`（供导航面板与 `/workspace-navigator` 直接消费），本文仅沉淀底层设计原则与物理规律，不重复双抄落位表。  
> **配套阅读**：[dev_and_software.md](./dev_and_software.md) · [git_and_agents.md](./git_and_agents.md) · [infra/README.md](../README.md)

---

## 一、四条底层设计原则

1. **无状态系统盘**：系统盘（通常 `C:`）只装操作系统、软件本体与可重建的编程运行环境（`uv` 虚拟环境、R/Rtools、IDE/Agent 本体与实时轻配置），不存放不可再生的业务与个人数据。
2. **多端统一工作区根**：所有机器遵循同一套 `WORKSPACE_ROOT` 6 大区逻辑骨架；各机硬件盘符与额外存储目录隔离于仓外本地配置（`~/.config/workspace-hub/local.json`），绝不硬编码进工作区代码或通用规范。
3. **单一权威源 + 零空壳（Pilot-First）**：初始化时仅建 6 个一级目录，二级及以下目录随真实项目迁入或新建按需创建；不预建空壳目录，不在多处维护重复规范。
4. **AI 原生与项目完全自治**：按**项目/任务**而非 AI 工具品牌建目录；通过项目级 `.gitignore` / `.aiignore` 控制大文件与凭据边界，具体项目内部结构、技术栈与行业规范完全由各项目自治。

---

## 二、6 大区物理边界与冷存约定

> 详细落位模板见 `registry/placement.json`；本节仅明确长期不变的物理边界。

| 一级目录 | 物理边界与权属 | 关键约束 |
|---|---|---|
| `00_Inbox\` | 纯临时缓冲与非 Git 赛马区 | 月底二选一（晋升正式区或清空）；**严禁放长期正式项目或 `git worktree`**；清理前跑 `--who-uses` 确认无工具绑定 |
| `10_Work\` | 雇主 / 工作业务区 | 与个人开发物理隔离；未显式标记 `sync: github` 的仓默认禁止推送外网远端；业务区内部是否按公司分层由业务区自治 |
| `20_Dev\` | 个人代码、工具库、插件与工程仓 | **严禁混入雇主明文数据、专属库表名与密钥**；`20_Dev\toolkits\` 强制全英文蛇形命名 + 100% 脱敏 + Git Tag 版本化；`apps_tools\` / `agent_plugins\` 无空格与特殊字符即可；`20_Dev\_worktrees\` 专供个人仓并行 Worktree |
| `30_Knowledge\` | 面向「人」的知识库、个人事务、深度调研与外部只读参考资料 | 轻文本与知识主库优先同步；外部只读学习包不与自研代码混放 |
| `40_Env\` | 面向「机器与 AI」的控制平面与脱敏轻资产（`workspace_ops\`、`ai_assets\`、`templates\`、`configs\`） | **严禁明文密码、API Key、OAuth 凭据与大体积运行缓存**；`workspace_ops\workspace_hub` 为唯一活跃治理仓 |
| `90_Archive\` | **可选物理冷存区**（先拆 `work\` 与 `personal\`，再按年份） | **不登记入 `registry/projects.yaml`**，全局 `.aiignore` 默认屏蔽，未登记 Git 扫描跳过整个 `90_Archive\`；公私分档便于日后整包剥离工作冷档而不误伤个人冷档 |

---

## 三、重素材隔离、两级归档与安全清理护栏

### 3.1 重素材与大文件本地隔离
- 个人代码仓（`20_Dev\`）中伴随的 GB 级媒体素材、海量拆包或发行安装包，一律放入项目内 `_local_assets\`（被 `.gitignore` 与 `.aiignore` 屏蔽）或工作区外的 `<App_Data>\_scratch\`，确保代码仓本体常年轻量可快速同步。
- 跨项目共享的大体积数据导出通过环境变量（如 `DATA_EXPORT_DIR`）读取，不跨项目重复拷贝，且严禁纳入 Git 与 AI 索引。
- 冻结或归档含大数据的项目前，建议清理可重跑的原始大 CSV 与临时缓存，仅保留脚本、轻量压缩底表、数据说明与最终报告。

### 3.2 局部 `_archive\` 与顶层 `90_Archive\` 的分界
- **项目内 `_archive\`**：仅保留最近 1~2 代仍需随时对照的历史版本。
- **顶层 `90_Archive\{work,personal}\`**：超过 6~12 个月不动、已正式停用或终止的项目，先跑 `py -3 ops/check_workspace.py --who-uses <路径>` 确认无跨机工具绑定，再按需整包移入冷存或直接清理。

### 3.3 不可逆清理护栏（Dry-Run 与同盘隔离）
- **先演练再动手**：任何批量清理、去重或跨目录迁移默认先 **Dry-Run** 核对受影响路径清单；高风险批量删除优先移至**同盘隔离目录**确认无误后再彻底清空，不直接硬删除。
- **删改名前必反查**：删除或重命名任意工作区目录（含未登记目录）前，先运行 `py -3 ops/check_workspace.py --who-uses <路径|id>` 检查本机与跨机工具绑定及 Git 未提交改动。

---

## 四、按上游演化关系分型的 4 类项目维护模式

「单一权威源 / 只移不拷 / 无状态系统盘」全盘通用，但项目内部结构须按上游演化关系区分，避免机械套用同一套模板：

| 项目形态 | 是否采用 `upstream/` + 独立补丁层 | 推荐维护方式 |
|---|:-:|---|
| **第三方上游持续更新 + 本地小改/汉化补丁** | 是 | 上游源码/基线、幂等补丁脚本与运行态严格解耦；上游升级后幂等重打补丁 |
| **纯自研工具 / 插件 / 通用框架** | 否 | 自己就是上游；原型期放 `20_Dev\experiments\`，定型后只移不拷迁入正式子区，按标准 Git 分支/Tag 迭代 |
| **基于外部模板深度分叉的长期个人资产** | 否 | 承认彻底分叉（Hard Fork），自身即唯一权威源；原始基线仅留冷备份 |
| **需严格可复现的版本化业务/分析项目** | 按「引擎 / 实例」解耦 | 通用计算逻辑脱敏沉淀至 `20_Dev\toolkits\`，具体业务实例冻结留档、新版本按新目录新老划断，不原地覆盖已冻结基线 |

---

## 五、工作区根级 `.aiignore` 实盘参考模板

> 以下模板与实盘 `WORKSPACE_ROOT\.aiignore` 保持一致：先屏蔽原始数据、二进制、构建产物与缓存，再精细放行 `outputs/` 下的轻量文本摘要，最后把凭据屏蔽段放在放行段之后，防止 `*.json` 误放行敏感配置文件（如 `odps_config.json`）。各项目可按需精简或加严。

```gitignore
# === 屏蔽全部原始/中间数据与重型资产 ===
**/data/*
!**/data/schema.md
data_exports/
_local_assets/
*.csv
*.tsv
*.parquet
*.feather
*.xlsx
*.xls
*.rds
*.rdata
*.RData
*.pkl
*.joblib
*.h5
*.onnx
*.safetensors
*.gguf
*.bin
*.pt
*.db
*.sqlite
*.zip
*.7z
*.rar

# === 屏蔽二进制、归档与运行缓存 ===
release/
dist/
build/
*.exe
90_Archive/
_archive/
_ai_runs/
renders/
*.log
__pycache__/
*.pyc
.ipynb_checkpoints/
node_modules/
.venv/
venv/
envs/
renv/library/
.Rproj.user/
.Rhistory
.RDataTmp*

# === outputs 精细控制：屏蔽大文件，放行各层轻量指标摘要供 AI 阅读 ===
**/outputs/**
!**/outputs/**/
!**/outputs/**/*.md
!**/outputs/**/*.txt
!**/outputs/**/*.json

# === 屏蔽本地凭据与私钥（置于 outputs 放行段之后，防 *.json 放行误漏敏感配置） ===
.env
.env.*
!.env.example
!.env.sample
!.env.template
*.odps
.odps
.odps.*
!.odps.example
odps_config.json
*.pem
*.key
```
