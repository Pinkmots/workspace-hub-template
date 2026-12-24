# `queue` · 全工作区施工队列（QUEUE.md）

> **最后更新**：2026-12-24（全新纯净模板基线）  
> **总驾驶舱**：[HUB.md](../HUB.md) · **在用域**：[active/BOARD.md](../active/BOARD.md) · **项目登记表**：[registry/projects.yaml](../registry/projects.yaml)  
> **合规**：本文件建议托管于个人私有 GitHub，**严禁写入真实业务库表名、SQL、客户明文数据或密钥**。

---

## 一、全局施工队列（新建 / 大改工作项）

> **WIP 纪律**：同时只推进 1 条工作主线（`Now`）+ 最多 1 条个人低耦合侧线。实际编码一律**单开对应独立项目目录**，完工回来更新本表与 [HUB.md](../HUB.md) §二。  
> **编号约定**：`task-01..` 仅作本表行内锚点方便 AI / 工具精确定位；跨文件或表内说明一律写「项目 `id` + 独立自洽的一句话人话」。

| ID | 范围 | 状态 | 工作项 | 涉及项目 | 验收与完成后动作 |
|---|---|---|---|---|---|
| `task-01` | 示例 | **Now** | （示例）在此登记你当前正在推进的新建或大改工作项 | `<project_id>` | 验收通过后在 `registry/projects.yaml` 改为 `domain: active`，并在 [BOARD.md](../active/BOARD.md) §三记 1 行 |

*(有新建或超出小修边界的大改造时，按 `task-02`… 追加进本表即可。)*

---

## 二、流转规则（`queue ↔ active` 与小修边界）

- **毕业上线（`queue → active`）**：验收通过（测试 / 对拍或既定目标达成）+ 项目 `README.md` 说明运行方式与入口 → 修改 [registry/projects.yaml](../registry/projects.yaml) 该项目为 `domain: active`（如为新建项目同步移除 `planned: true`）+ 在 [active/BOARD.md](../active/BOARD.md) §三记 1 行。
- **回炉大改（`active → queue`）**：需求超出小修边界（改接口、改口径、跨项目重构或出新大版本）且**实际开工进入 `Now`** → 在本表登记工作项 + 将该项目 `domain` 翻为 `queue` + 在 [active/BOARD.md](../active/BOARD.md) §三记 1 行（验收完再翻回 `active`）；仅 `Parked` 停泊规划留在 `active`。
- **小修边界（留 `active` 不进本表）**：一次会话内可完成、不改接口、不改口径、不出新大版本 → 直接单开对应项目目录处理，记入 [active/BOARD.md](../active/BOARD.md) §二即可。
- **项目自治边界**：各项目内部是否配置 `AGENTS.md`、`.aiignore`、行业门禁或测试体系完全由项目自身自治，本队列不强加统一内容模板。
