# 工作区导航插件（`workspace-navigator` v3.0）

> **定位**：多端通用 Antigravity MCP App 可视化入口 + 按需 `/workspace-navigator` 手动斜杠命令 + DSH 共享单一源 Skill。  
> **日常对话零注入契约**：
> 1. **Skill 关闭自动注入**：`SKILL.md` 声明 `disable-model-invocation: true`，仅在手动输入 `/workspace-navigator` 时按需加载；
> 2. **MCP 工具仅面板可见**：全部 MCP 工具（含 `nav_who_uses`、`nav_run_dir_stats`）统一声明 `visibility: ["app"]`，日常对话 0 token 占用；
> 3. **零机器硬编码**：`mcp_config.json` 仅使用 `${PLUGIN_ROOT}`，服务端按 `env -> ~/.config/workspace-hub/local.json -> 相对回退` 定位 `WORKSPACE_ROOT`、`hub_root` 与单机 `extra_roots`。

---

## 一、面板 4 页签能力一览

| 页签 | 核心能力 |
|---|---|
| **项目导航** | 顶部可折叠 2~3 行高危警示条（读 `placement.json`）+ `HUB.md` 总驾驶舱（`Now`/`Next` 双列 + `Parked` 通栏标签，超长支持原地点击展开）+ 四域卡片（`hub` / `queue` / `active` 点击筛选，**点击 `infra` 卡片切换至「反查与空间」基建功能区，点卡片底部链接直达 `infra/README.md`**）；详情页首屏秒读跨机快照存在态与绑定，按需一键触发实时 `--who-uses` |
| **新建与落位** | 动态读取 `registry/placement.json` 的通用 10 大场景与物理边界，填参数实时生成路径、复制或带入当前对话 |
| **反查与空间** | 任意路径 / 项目 ID 递归 `--who-uses` 实时反查（含未登记目录与 Worktree）+ **跨机 `.stats` 空间占用汇总面板**（6 大区与已登记项目）+ 通用护栏与核心文档直达 |
| **工作区体检** | 按需运行 `ops/check_workspace.py --json`（纯只读 / 可选 `--strict-dirty` 与显式刷新本机绑定快照），实时展示 6 项体检与各仓 `local core.hooksPath` 状态 |

---

## 二、按需一键部署与验收（显式 Opt-in）

`ops/deploy.ps1` 默认不安装插件；在任意机器拉取 `workspace_hub` 后，显式传入 `-EnablePlugin` 即可自动调用本目录 `sync_plugin.ps1` 并更新 `~/.config/workspace-hub/local.json`：

```powershell
pwsh -File ops/deploy.ps1 -EnablePlugin
```

如修改了 `ui/src/`，先在 `ui/` 运行 `npm run build` 更新预编译 `ui/dist/panel.html`（已入 Git，他机拉取即用、无需 Node），再跑 `pwsh -File ops/deploy.ps1 -EnablePlugin` 并**刷新 / 重启 AGY MCP Server**。

- **AGY 插件管理页**：[工作区导航](customization://workspace-navigator)
- **服务端冒烟测试**：`py -3 -B plugins/workspace-navigator/server/nav_mcp_server.py --smoke-test`
