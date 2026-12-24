# 全局 Git 防泄露与防误推护栏模板（`infra/git_guard/` · v3）

> **定位**：托管于 `workspace_hub/infra/git_guard/` 的**多端统一全局 Git 安全护栏模板**，零后台常驻、支持 Worktree 与多端平等部署。
>
> **脱敏红线**：本目录仅存通用规则与卫士模板，严禁写入任何公司库表名、真实凭据或单机路径；本机私有规则（如公司表前缀、内网远端白名单）存放于未跟踪的 `~/.config/git/local_patterns.json`。

---

## 一、模板清单（5 文件 · 强制 LF 行尾）

| 文件 | 安装目标（`~/.config/git/`） | 职责 |
|---|---|---|
| `ignore` | `~/.config/git/ignore` | 全局 `core.excludesfile`：兜底屏蔽 `**/data/*`（放行 `!**/data/schema.md`）、大表格、权重、压缩包、构建产物与本地凭据文件 |
| `hooks/pre-commit` | `~/.config/git/hooks/pre-commit` | 全局提交前入口（POSIX `sh`，`set -uf` + `${HOME}` + `--no-renames` + `--git-common-dir` 兼容 Worktree 链式透传本地钩子） |
| `hooks/pre_commit_secret_guard.py` | `~/.config/git/hooks/pre_commit_secret_guard.py` | Python 卫士：拦 `>20 MB`、强拦 `**/data/*`（放行 `data/schema.md`）、禁传后缀、有/无引号密钥赋值、主流 Token 前缀（`LTAI`/`AKIA`/`gh*`/`sk-`/`AIza`/`xox*`/`glpat-`/`ark-`）、PEM 私钥头及可选 `~/.config/git/local_patterns.json`；命中永不回显真值（`[REDACTED]`） |
| `hooks/pre-push` | `~/.config/git/hooks/pre-push` | 全局推送前入口（缓存回放 stdin 兼容仓内本地 `pre-push`、`--git-common-dir` 兼容 Worktree、异常 Fail-Closed） |
| `hooks/pre_push_guard.py` | `~/.config/git/hooks/pre_push_guard.py` | 远端边界卫士：`WORKSPACE_ROOT` 内仅精确匹配 `registry/projects.yaml` 中 `sync: github` 的仓放行外网远端（`ssh -G` 与 `insteadOf` 展开防绕过）；`local_git` / `manual` / 未登记仓硬拦外网推送（允许本地路径 `--bare` 离线中转）；仓外合法仓默认放行 |

---

## 二、一键安装与校验

新机拉取 `workspace_hub` 后直接运行一键部署脚本即可自动完成 LF 归一化拷贝与全局 Git 配置绑定：

```powershell
pwsh -File ops/deploy.ps1
```

验证安装状态与 SHA-256 一致性：

```powershell
py -3 ops/check_workspace.py --strict-dirty
```

---

## 三、可选单机私有扩展（`~/.config/git/local_patterns.json`，不入 Git）

如需在本机额外拦截特定业务表前缀（仅在指定区生效）或放行内网 Git 主机，可在仓外创建 `~/.config/git/local_patterns.json`：

```json
{
  "apply_zones": ["20_dev", "40_env"],
  "corp_table_patterns": [],
  "allowed_push_hosts": []
}
```

> **应急放行开关**：仅在明确知情的应急场景下可使用 `SKIP_GITLEAKS=1`（跳过 Gitleaks 层，Python 与 Shell 层仍生效）或 `SKIP_PRE_PUSH_GUARD=1`（跳过 `pre-push` 远端卫士）。
