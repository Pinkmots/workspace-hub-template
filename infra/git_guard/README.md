# 全局 Git 防泄露与防误推护栏模板（`infra/git_guard/` · v3.4）

> [!WARNING]
> **适用口径（启用前必读）**：本目录是面向**严苛风控 / 数据科学场景**的参考实现——默认硬拦截 `.csv` 及任意路径下的 `**/data/*` 目录（会误拦普通 Web/后端项目的 `src/data/*.py` 等文件），且依赖 `gitleaks`。`ops/deploy.ps1` 默认**不部署**本模块；在显式传入 `-EnableGitGuard` 启用前，请按自身技术栈审阅并裁剪 `ignore`、`FORBIDDEN_EXTS` 与 `_is_blocked_data_path`。

> **定位**：托管于 `workspace_hub/infra/git_guard/` 的**多端统一全局 Git 安全护栏模板**（按需显式 Opt-in），零后台常驻、支持 Worktree、支持自定义分区与仓外 `hub` 部署。
>
> **脱敏红线**：本目录仅存通用规则与卫士模板，严禁写入任何公司库表名、真实凭据或单机路径；本机私有规则（如内部表前缀、内网远端白名单）存放于未跟踪的 `~/.config/git/local_patterns.json`。

---

## 一、模板清单（5 文件 · 强制 LF 行尾）

| 文件 | 安装目标（`~/.config/git/`） | 职责 |
|---|---|---|
| `ignore` | `~/.config/git/ignore` | 全局 `core.excludesfile`：兜底屏蔽 `**/data/*`（放行 `!**/data/schema.md`）、大表格、权重、压缩包、构建产物与本地凭据文件 |
| `hooks/pre-commit` | `~/.config/git/hooks/pre-commit` | 全局提交前入口（POSIX `sh`，`set -uf` + `${HOME}` + `--no-renames` + `--git-common-dir` 兼容 Worktree 链式透传本地钩子） |
| `hooks/pre_commit_secret_guard.py` | `~/.config/git/hooks/pre_commit_secret_guard.py` | Python 卫士：拦 `>20 MB`、强拦 `**/data/*`（放行 `data/schema.md`）、禁传后缀、有/无引号密钥赋值、主流 Token 前缀（`LTAI`/`AKIA`/`gh*`/`sk-`/`AIza`/`xox*`/`glpat-`/`ark-`）、PEM 私钥头及 `~/.config/git/local_patterns.json`（同步扫描正文与暂存路径/文件名；配置文件语法/正则出错 Fail-Closed 并报行列号与 `--no-verify` 逃生提示；对 `workspace_hub` 本体默认启用全部私有规则，支持规则级 `"exclude_hub": true` 豁免）；命中永不回显真值（`[REDACTED]`） |
| `hooks/pre-push` | `~/.config/git/hooks/pre-push` | 全局推送前入口（缓存回放 stdin 兼容仓内本地 `pre-push`、`--git-common-dir` 兼容 Worktree、异常 Fail-Closed） |
| `hooks/pre_push_guard.py` | `~/.config/git/hooks/pre_push_guard.py` | 远端边界卫士：`WORKSPACE_ROOT` 内（及仓外 `workspace_hub` 本体）仅精确匹配 `registry/projects.yaml` 中 `sync: github` 的仓放行外网远端（`ssh -G` 与 `insteadOf` 展开防绕过），或命中 `allowed_push_hosts`；`local_git` / `manual` / 未登记仓硬拦外网推送（允许本地路径 `--bare` 离线中转）；工作区外其他合法仓默认放行 |

---

## 二、按需安装与校验（显式 Opt-in）

按自身技术栈审阅并裁剪规则后，在主工作树根目录显式传入 `-EnableGitGuard` 完成 LF 归一化拷贝与全局 Git 配置绑定：

```powershell
pwsh -File ops/deploy.ps1 -EnableGitGuard
```

验证安装状态与 SHA-256 一致性：

```powershell
py -3 -B ops/check_workspace.py --strict-dirty
```

---

## 三、可选单机私有扩展（`~/.config/git/local_patterns.json`，不入 Git）

如需在本机额外拦截特定内部表名/关键词或放行内网 Git 主机，可在仓外创建 `~/.config/git/local_patterns.json`（`zones` 支持填 `placement.json` 中自定义的区 `key` 或一级目录名；省略 `zones` 时默认作用于所有 `public_sanitize: true` 分区；对 `workspace_hub` 本体默认全量生效，可对单条规则加 `"exclude_hub": true` 豁免；文件若存在语法/正则错误将触发 Fail-Closed 并输出精确行列号）：

```json
{
  "allowed_push_hosts": [
    "gitlab.internal.example"
  ],
  "rules": [
    {
      "name": "internal_table_prefix",
      "pattern": "\\b(?:dwd|ods)_secret_prefix_[a-z0-9_]+",
      "zones": ["dev", "env"]
    },
    {
      "name": "dev_only_keyword",
      "pattern": "\\binternal_project_codename\\b",
      "zones": ["dev", "env"],
      "exclude_hub": true
    }
  ]
}
```

> **应急放行开关**：仅在明确知情的应急场景下可使用 `SKIP_GITLEAKS=1`（跳过 Gitleaks 层，Python 与 Shell 层仍生效）或 `SKIP_PRE_PUSH_GUARD=1`（跳过 `pre-push` 远端卫士）；单行确属无害说明命中私有规则时，可在行尾加 `guard:allow-local-pattern`。
