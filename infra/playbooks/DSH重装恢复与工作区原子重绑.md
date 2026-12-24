# DeepSeek Harness (`dsh`) 重装全量恢复与工作区原子重绑剧本

> **定位**：合并提纯自 DSH 全量保存蓝图与公司/家里双端实战验证的源码级四阶段原子重绑技术（已剔除实测不存在的旧 `sessions repair --fix --map` 死命令与单机映射表）。涵盖两大场景：**① 重装系统全量保存/恢复**；**② 工作区目录搬家后的三处原子重绑**。

---

## 一、DSH 核心目录结构与重装全量保存

### 1.1 五大物理落盘位置
| # | 组成 | 路径 | 丢失后果 |
|---|---|---|---|
| 1 | 离线安装包缓存 | `%LOCALAPPDATA%\@deepseek-aidsh-desktop-updater\installer.exe` | 只能联网装新版，可能版本漂移 |
| 2 | DSH 数据主目录 | `%USERPROFILE%\.dsh\` | 插件/配置/会话/凭据/内置运行时全丢 |
| 3 | Electron 外壳用户数据 | `%APPDATA%\@deepseek-ai\dsh-desktop\` | 更新通道、本地 UI 状态丢 |
| 4 | C 盘默认工作区（如未迁出） | `%USERPROFILE%\Documents\deepseek-harness\` | default-workspace 文件丢 |
| 5 | 宠物挂件数据（可选） | `%APPDATA%\dsh-pet-electron-helper\` | 挂件状态丢 |

- **`.dsh\` 内部构成**：`profiles\desktop\`（插件与 `node_modules`）、`electron\`、**`dsh-runtimes\`**（内置 Node/pnpm/Python 运行时）、`dsh-config-manager\`、**`sessions\`**（`session.v4.jsonl.zstd`）、**`storages\`**（`workspace.json` + `session_projcache\`）、`attachments\`、**`.credentials.yaml`**（明文 API Key / GitHub Token）。
- **为什么不能仅靠自带导出包**：`dsh-config-manager` 导出 zip 不含 `profiles`（`node_modules`）、内置运行时与安装包，恢复需联网且插件版本易漂移；**整目录镜像为主线，导出 zip 仅作兜底与加密上云**。

### 1.2 系统依赖与硬红线
1. **必须先装 PowerShell 7**（DSH `pwsh` 工具强依赖）；Node/Python DSH 自带非必需；
2. **🚨 严禁导入旧 `user-env.reg`**：备份系统环境变量仅作只读对照，导入旧 `.reg` 会把旧 Conda/旧盘符污染回新系统；
3. **🚨 安全红线**：`.dsh\.credentials.yaml` 为明文凭据，仅存本地盘或 BitLocker 加密移动盘，严禁上传公网盘；若需云端兜底，只上传 `dsh-config-manager` 勾选加密后的导出 zip，恢复后按需轮换 Token。

### 1.3 两轮备份法与整镜像恢复流程
1. **备份包构成**：`01-installer\`（实时复制 updater 缓存 + sha512）、`02-dsh-home\.dsh\`、`03-electron-userdata\`（排除 Chromium 缓存）、`05-default-workspace\`、`06-config-export\`、`MANIFEST.json` + `SHA256SUMS.txt`。
2. **两轮拷贝防半写**：
   - 第 1 轮（可开着 DSH）：`robocopy /MIR` 先把 99% 体积落盘；
   - 第 2 轮（**必须托盘彻底退出 DSH**，脚本先断言 `DeepSeek Harness` 进程不存在）：跑增量 `最终备份.bat` + 重算 SHA256，防止 `sessions` 与 LevelDB 半写损坏。
3. **恢复顺序**：
   - 重装 PowerShell 7 → 用 `01-installer` 安装匹配版本 DSH（装完**不要启动**）→ 路径从 `$env:USERPROFILE` / `$env:APPDATA` 动态还原镜像 → **必清运行锁**：删除 `dsh-config-manager\locks\*`、`running\*.json`、`tmp\*` → 如账户名或工作区路径有变，先执行下文第二节原子重绑 → 启动 DSH（首次启动先不点自动升级）并核验。
4. **3 级兜底阶梯**：
   - ① 看 `%APPDATA%\@deepseek-ai\dsh-desktop\logs\` 并清 `locks\*` / `running\*.json`；
   - ② 用 `06-config-export\` 走 GUI「设置 → 备份与迁移 → 导入」；
   - ③ 用备份安装包覆盖重装（不清用户数据）后再跑镜像还原。

### 1.4 通用风险速查
| 风险 | 对策 |
|---|---|
| nightly 自动更新导致版本/格式漂移 | 首次启动暂不点更新；升级后重绑前须重新验证 `session.v4` 格式 |
| pnpm `node_modules` 绝对路径记录 | 日常无影响；后续增删插件联网触发一次重建即可 |
| 备份/重绑时 DSH 仅关窗口未退托盘 | 必须托盘彻底退出；脚本内强制 `tasklist` 进程门禁拒绝执行 |
| 恢复后残留锁/心跳误判实例存在 | 恢复脚本自动清空 `locks\*`、`running\*.json`、`tmp\*` |

---

## 二、工作区与会话原位原子重绑技术原理（源码级验证）

> 当工作区目录搬家或换盘符/换用户名时，**不要寻找不存在的 CLI `--map` 命令**；在 DSH 彻底关闭状态下，由 AI 按以下实测原理生成一次性 Node 脚本执行（用完即删）。

### 2.1 三处路径依赖 + 关联缓存（`app.asar` 源码复核）
1. **会话目录名编码 `projectKey()`**：
   - 落盘路径：`~\.dsh\sessions\--<编码>--\<session-id>\session.v4.jsonl.zstd`（兼容主会话与 Subagent 子会话）；
   - 编码规则：将 `/ \ :` 连续字符折为 `-`；非 `[A-Za-z0-9._-]` 字符转 `~XXXX`（UTF-16 大写 4 位十六进制）；首尾包 `--`（slug 截断 ≤251 字符）。
2. **会话文件 Zstd 多帧结构与 Node 24 硬坑**：
   - `session.v4.jsonl.zstd` 为标准 RFC 8878 多帧串联：第 1 帧仅装首行 `{"type":"session",...,"cwd":"<工作区路径>"}` 且带 `ZSTD_c_checksumFlag: 1`；
   - **写入方式**：用 `scanFirstZstdFrame` 解析第 1 帧边界，**仅替换首行 `cwd` 并重压第 1 帧（保留 checksum）**，第 2~N 帧原始字节**零改动拼接**；历史事件正文里的 `tool/result` `cwd` 属历史事实，绝不改写。
   - **🚨 Node 24 实测硬坑**：`zlib.zstdDecompressSync(buf)` 对多帧串联 `.zstd` 默认**只解第 1 帧**！脚本做全流回读校验时，必须按 RFC 8878 帧头逐帧循环解析并解压全部帧。
3. **工作区注册表 `~\.dsh\storages\workspace.json`**：
   - 存 uuid + `fs.realpathSync.native` 规范大小写路径 + 会话列表；**硬约束：1 个物理目录只能绑定 1 个工作区**（把两项目合并到同一目录会孤立另一方会话）。
   - 若仅更换 Windows 用户名，整个 `.dsh` 中含旧用户名的明文位置也仅 `workspace.json` 与默认工作区会话首帧。
4. **侧栏标题缓存 `~\.dsh\storages\session_projcache\sessions\*.json`**：
   - 源码虽会在 `cwd` 不匹配时自动失效重建，但**同步替换其中 3 处 `cwd` 字段**（`record.identity.cwd`、`record.rows.workingDirectory.val`、`record.rows.forgeWorktree.val.cwd`）可让重开 DSH 后侧栏历史对话标题瞬间恢复。

### 2.2 单工作区四阶段原子提交（零半迁死锁）
| 阶段 | 动作 | 保护与回滚机制 |
|:-:|---|---|
| **A. 暂存新会话** | 建新父目录并取 `fs.realpathSync.native`；在 `--<新编码>--` 写入仅重压第 1 帧的新 `.zstd`（不删旧目录） | 逐帧全流回读校验 + 尾帧字节一致校验；失败自动清暂存 |
| **B. 迁移目录** | 同盘用 `fs.renameSync` 秒移；跨分区用 `robocopy /E /COPY:DAT /XJ` + 文件数/字节双校验（暂留源盘只读观察），并**同步落盘 `journal.json`** | 目录被占用则报错并清阶段 A 暂存，原状态零污染；若目录已提前搬完则幂等跳过 Move 只重绑身份 |
| **C. 原子换注册表** | 更新 `workspace.json`（先写 `.tmp` 再 `renameSync` 原子替换）+ 同步更新 `session_projcache` 3 处 `cwd` + 落盘 `journal.json` | 校验工作区与会话总数完整 |
| **D. 清理旧会话** | 前三步全成功后，仅删旧编码目录下的 `session.v4.jsonl.zstd` 并用 `rmdirSync` 删空目录 | 拒绝删非空目录，杜绝误删未知文件 |

### 2.3 标准执行与回滚协议
1. **前置强制动作**：托盘彻底退出 DSH → 整包备份 `~\.dsh\{sessions, storages\workspace.json, storages\session_projcache}` 至 `90_Archive\personal\dsh_backup_<时间戳>\` → 不碰 `attachments`/`profiles`/插件/`skills`/业务文件内容；
2. **先干跑 → 单试点 → 全批量**：
   - 默认只读 Dry-Run 全帧校验 100% `.zstd` 0 报错；
   - 用 `--only` 先迁 **1 个小工作区** → 重开 DSH 人工验 4 项（新路径可见 / 旧会话可读可续聊 / 新建对话落新编码目录 / 侧栏标题正常）；
   - 再次托盘退出 DSH → 批量迁完剩余工作区 → 重开全量抽检并在 `dsh-config-manager` 重拍快照；
3. **配套一键回滚**：同步生成 `dsh_rollback.js <backupDir> [--apply]`，读取 `journal.json` 逆序还原目录并原子覆回备份的 `workspace.json`、`sessions` 与 `session_projcache`。
