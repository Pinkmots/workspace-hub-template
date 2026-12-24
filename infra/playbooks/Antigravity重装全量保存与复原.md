# Antigravity (`agy`) 重装系统全量保存与无损复原剧本

> **定位**：当需要格盘重装 Windows 或换机并完整复原 Antigravity 桌面端（含汉化 `app.asar`、历史对话/Brain、摘要 SQLite、插件/MCP、Codex 主题与 `agy` CLI）时，将本文交给 AI 按当下实盘版本生成备份/复原脚本。  
> **复原预期**：除受 Windows DPAPI 限制需**重新登录 1 次 Google 账号**外，其余历史对话、记忆、项目映射、汉化、主题、插件、UI 布局与 `agy` 命令均可 **100% 复原**。

---

## 一、备份前 6 项动态核查清单（严禁按旧版本硬编码）

1. **版本与汉化核查**：核对 `%LOCALAPPDATA%\Programs\antigravity\version`、注册表卸载项 GUID 及 `resources\app.asar` 是否已打汉化补丁；
2. **项目路径映射核查**：扫描 `%USERPROFILE%\.gemini\config\projects\*.json`，确认每个项目的 `folderUri` 与目标机 `D:\Workspace\` 新路径对齐；
3. **插件 / Sidecar / Skills / MCP 核查**：扫描 `%USERPROFILE%\.gemini\config\plugins\`、`config.json`、`mcp_config.json`；
4. **Codex 主题与快捷方式核查**：复查计划任务 `\AntigravityCodexThemeDaemon`、守护脚本（`.vbs` / `.mjs`）与桌面/开始菜单快捷方式启动参数；
5. **基础运行环境核查**：确认目标机已就位 `Node.js`、`Git`、`PowerShell 7`、`uv` + `C:\uv_envs\`（官网 Python 母本严守 `PrependPath=0`）；
6. **备份目标盘空间与保密性**：确认离线本地备份目录（如 `H:\Backups\OS_Reinstall_YYYYMMDD\agents_full\antigravity\`）空间充足。

---

## 二、6 大核心保存目录与过滤策略

| 类别 | 源路径 | 过滤与注意事项 |
|---|---|---|
| **核心大脑与配置** | `%USERPROFILE%\.gemini\` | **全量备份**（含 `antigravity/` 对话、brain、`conversation_summaries.db`、`codex-theme/`、`scripts/`、`config/`、`projects/*.json`、`antigravity-cli/`、`.env`、`settings.json`）。**跳过符号链接 `antigravity-cli\cli.log`** 防报错。 |
| **客户端启动参数** | `%USERPROFILE%\.antigravity\` | 含 `argv.json`（如 `remote-debugging-port: 9222`）与 `settings.json`。 |
| **客户端 UI 状态** | `%APPDATA%\Antigravity\` | **备份时剔除 9 个纯缓存/日志目录**：`Cache`、`Code Cache`、`GPUCache`、`GrShaderCache`、`ShaderCache`、`DawnGraphiteCache`、`DawnWebGPUCache`、`logs`、`crashes`。保留 `app_storage.json`、`window_state.json`、`Preferences`、`User\globalStorage\storage.json`、`Local Storage\`、`Session Storage\`、`Dictionaries\`。 |
| **桌面端程序本体** | `%LOCALAPPDATA%\Programs\antigravity\` | 连同已打汉化的 `resources\app.asar` 一并保存，重装后免重下、防新版破坏汉化或主题。 |
| **CLI 程序本体** | `%LOCALAPPDATA%\agy\` | `agy.exe` 命令行程序。 |
| **CLI 本地目录** | `%LOCALAPPDATA%\antigravity\` | `bin\` 与 `staging\`。 |

> **排除项**：业务工作区目录由主工作区备份独立承接，不在此重复打包；PowerShell Profile 与 `PYTHONUTF8=1` 由环境剧本统一配置，不覆写整份 Profile。

---

## 三、Windows 系统级集成重建清单（重装 C 盘必丢，由复原脚本按当前用户重建）

1. **URL 协议注册表（决定浏览器 OAuth 登录回跳是否生效）**：
   - `HKCU\Software\Classes\antigravity` → `(Default) = URL:antigravity`、`URL Protocol = ""`
   - `HKCU\Software\Classes\antigravity\shell\open\command` → `"<UserProfile>\AppData\Local\Programs\antigravity\Antigravity.exe" "%1"`
2. **应用卸载项注册表**：`HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\<当前 GUID>`（路径动态写入当前 `<UserProfile>`）。
3. **带调试参数的快捷方式（决定 Codex 主题是否生效）**：
   - 桌面与开始菜单 `Antigravity.lnk`：目标指向 `Antigravity.exe`，参数 **`--remote-debugging-port=0`**。
4. **开机自启计划任务 `\AntigravityCodexThemeDaemon`**：
   - 触发器：`AtLogon`（当前用户）；动作：`wscript.exe //B //NoLogo "<UserProfile>\.gemini\antigravity\codex-theme\AntigravityCodexThemeDaemon.vbs"`。
   - **🚨 关键坑**：**不能直接导入旧系统导出的任务 XML**（内含旧系统用户 SID），必须在新系统上以当前用户身份重新注册。
5. **用户 `PATH` 幂等追加**：将 `<UserProfile>\AppData\Local\agy\bin` 幂等追加至用户 `PATH`（不覆盖现有 `PATH`）。

---

## 四、备份与复原脚本硬性技术规格

### 4.1 备份脚本（UTF-8 with BOM，防 PS 5.1 乱码）
1. **🚨 进程安全门禁**：因已开启 `runInBackground: true`，关闭主窗口后 AGY 仍驻留托盘！备份前必须检测 `Antigravity.exe`、`agy.exe` 以及命令行含 `antigravity-codex-daemon` 的 `node.exe` 全部彻底退出，防止 `conversation_summaries.db`（及 `-wal`/`-shm`）损坏。
2. **稳定拷贝与校验**：统一使用 `robocopy /E /COPY:DAT /R:2 /W:1 /XJ`（跳过符号链接），并输出 `manifest.json` 记录关键文件（`conversation_summaries.db`、`config.json`、`app_storage.json`、`app.asar`）的 SHA256。

### 4.2 复原脚本
1. **🚨 DPAPI 冲突过滤（必做）**：复原 `%APPDATA%\Antigravity\` 时，**必须跳过** `Local State`、`Network\`、`Partitions\`、`lockfile`、`DevToolsActivePort`（防止旧系统 DPAPI 密钥导致 Electron `safeStorage` 与 Cookie 异常）。
2. **动态路径改写**：
   - 按目标机新路径更新 `%USERPROFILE%\.gemini\config\projects\*.json` 中的 `folderUri`（URI 编码格式如 `file:///d%3A/Workspace/...`）；
   - 更新 `%APPDATA%\Antigravity\app_storage.json` 中的 `builtinBrowserDownloadDir`；
   - 若用户名或 `node.exe` 路径变更，同步改写 `antigravity-codex-daemon.mjs` 与 `AntigravityCodexThemeDaemon.vbs`；
   - **免重装原位切换技巧**：若正在 AGY 对话中整理工作区，可由 AGY 生成独立外部 `.ps1` 切换脚本 → 托盘彻底退出 AGY → 在外部 PowerShell 运行脚本完成工作区复制 + JSON 改写 → 重开 AGY 无缝续聊。
3. **复原后验收**：通过带 `--remote-debugging-port=0` 的快捷方式启动 → 重登 Google 账号验证 `antigravity://` 回调 → 检查历史对话/项目路径/汉化/Codex 主题/`agy --version`。

---

## 五、安全红线

- `%USERPROFILE%\.gemini\` 包含 `.env`、`oauth_creds.json`、`google_accounts.json` 等本地凭据，**仅存本地离线备份或加密 U 盘，严禁上传公网盘**；
- 重装 Windows 时尽量沿用原用户名（如 `<YourUserName>`），可最大程度减少用户目录路径修复工作量。
