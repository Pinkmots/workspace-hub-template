# Win11 免重装扩 C 盘、多盘 `AI_Lab` 骨架与灾备剧本

> **定位**：通用多盘工作站（如 1T SSD + 2T SSD + 大容量 HDD）免重装合区与落地的实战参考，保留所有跨机/重装/灾备可复用脚本、黄金命令与硬红线。主工作区 6 大骨架脚本 A 见 [dev_and_software.md](../specs/dev_and_software.md)。

---

## 一、多盘架构分工与扩展区职责红线

| 物理硬盘角色 | 建议分区 | 核心定位 | 未来重装系统时处理 |
|---|---|---|---|
| **主系统 SSD（~1TB）** | 单整盘 `C:` (GPT) | 无状态系统、常规软件、`uv` / `C:\uv_envs\` / R / CUDA / IDE / Agent 本体与实时轻配置 | **随时可安全格盘重装** |
| **热数据 SSD（~2TB）** | 单整盘 `D:` (GPT) | `D:\Workspace\` + `D:\AI_Lab\` + `D:\Games\` + `D:\App_Data\` | **严禁格式化，重装后认亲** |
| **冷存储 HDD（大容量）** | 单整盘 `H:` (GPT) | `Games_Archive\` + `Storage\` + `Backups\` + `Archive_Cold\` | **严禁格式化，长期冷存** |

| 扩展目录 | 核心作用 | 应该放什么 | 严禁放什么 |
|---|---|---|---|
| `D:\AI_Lab\00_Scratch\` | 重型试验沙盒与 GPU 包缓存 | 大体积一次性 AI 实验、`_cache\{pip,uv,torch,torchinductor}` | 长期正式仓库 |
| `D:\AI_Lab\10_Local_AI\` | 本地大模型与微调实验室 | `unsloth\` 工程与 `.venv`、`model_weights\`（HF/GGUF/Ollama/ModelScope/ComfyUI）、`datasets\`、`inference\` | 雇主/工作敏感真实数据 |
| `D:\AI_Lab\20_AI_Media\` | AI 视频与多媒体创作区 | `comfyui\` 绿色整合包、`assets\`、`projects\{workflows,video_edits}`、`renders\` | 业务代码、长期冷视频 |
| `D:\AI_Lab\30_Agent_Lab\` | 重型 Agent 实验与拆包沙盒 | `plugins_lab\`（如 `app-asar` 拆包）、`downloads\` | 与 `20_Dev` 重复的正式仓 |
| `D:\Games\` | 热游戏高速区 | `SteamLibrary\`、`WeGameApps\` | 长期吃灰老游戏、录屏 |
| `D:\App_Data\` | 高频持久化软件数据与便携工具 | `WeChat\`、`QQ\`、`WXWork\`、`Feishu\`、`DingDing\`、`Huawei_Share\`、`Portable_Tools\` | 几十 GB 手机整机冷备 |
| `H:\Backups\` | 重装与容灾保险箱 | 整盘镜像、环境快照、`Phone_HiSuite\`、`Workspace_Mirror\`、`Game_Saves\`、`Model_Cold_Storage\` | 临时草稿 |

---

## 二、脚本 B：初始化多盘扩展区骨架与 AI 缓存拦截环境变量

### 2.1 脚本 B（幂等建 `D:\` 扩展区与 `H:\` 冷存储骨架）
```powershell
$HomeDDirs = @(
    "D:\AI_Lab\00_Scratch\_cache\pip",
    "D:\AI_Lab\00_Scratch\_cache\uv",
    "D:\AI_Lab\00_Scratch\_cache\torch",
    "D:\AI_Lab\00_Scratch\_cache\torchinductor",
    "D:\AI_Lab\10_Local_AI\unsloth",
    "D:\AI_Lab\10_Local_AI\model_weights\huggingface",
    "D:\AI_Lab\10_Local_AI\model_weights\ollama",
    "D:\AI_Lab\10_Local_AI\model_weights\modelscope",
    "D:\AI_Lab\10_Local_AI\model_weights\gguf",
    "D:\AI_Lab\10_Local_AI\model_weights\comfyui\checkpoints",
    "D:\AI_Lab\10_Local_AI\model_weights\comfyui\loras",
    "D:\AI_Lab\10_Local_AI\model_weights\comfyui\vae",
    "D:\AI_Lab\10_Local_AI\model_weights\comfyui\controlnet",
    "D:\AI_Lab\10_Local_AI\model_weights\comfyui\clip",
    "D:\AI_Lab\10_Local_AI\model_weights\comfyui\diffusion_models",
    "D:\AI_Lab\10_Local_AI\model_weights\comfyui\text_encoders",
    "D:\AI_Lab\10_Local_AI\model_weights\comfyui\clip_vision",
    "D:\AI_Lab\10_Local_AI\model_weights\comfyui\upscale_models",
    "D:\AI_Lab\10_Local_AI\datasets",
    "D:\AI_Lab\10_Local_AI\inference",
    "D:\AI_Lab\20_AI_Media\comfyui",
    "D:\AI_Lab\20_AI_Media\assets",
    "D:\AI_Lab\20_AI_Media\projects\workflows",
    "D:\AI_Lab\20_AI_Media\projects\video_edits",
    "D:\AI_Lab\20_AI_Media\renders",
    "D:\AI_Lab\30_Agent_Lab\antigravity",
    "D:\AI_Lab\30_Agent_Lab\plugins_lab",
    "D:\AI_Lab\30_Agent_Lab\downloads",
    "D:\Games\SteamLibrary",
    "D:\Games\WeGameApps",
    "D:\App_Data\WeChat",
    "D:\App_Data\QQ",
    "D:\App_Data\WXWork",
    "D:\App_Data\Feishu",
    "D:\App_Data\DingDing",
    "D:\App_Data\Huawei_Share",
    "D:\App_Data\Portable_Tools"
)
$HomeHDirs = @(
    "H:\Games_Archive",
    "H:\Storage\Downloads",
    "H:\Storage\Media\Game_Videos",
    "H:\Storage\Media\AI_Videos",
    "H:\Storage\Installers\Drivers",
    "H:\Backups\Workspace_Mirror",
    "H:\Backups\Phone_HiSuite",
    "H:\Backups\Game_Saves",
    "H:\Backups\Model_Cold_Storage",
    "H:\Archive_Cold"
)
foreach ($d in ($HomeDDirs + $HomeHDirs)) { New-Item -ItemType Directory -Path $d -Force | Out-Null }
```

### 2.2 AI 缓存与权重拦截环境变量（新开终端生效）
```powershell
[Environment]::SetEnvironmentVariable("WORKSPACE_ROOT", "D:\Workspace", "User")
[Environment]::SetEnvironmentVariable("DATA_EXPORT_DIR", "D:\Workspace\10_Work\<org>\shared\exports", "User")
[Environment]::SetEnvironmentVariable("PYTHONUTF8", "1", "User")
[Environment]::SetEnvironmentVariable("AI_LAB_ROOT", "D:\AI_Lab", "User")
[Environment]::SetEnvironmentVariable("HF_HOME", "D:\AI_Lab\10_Local_AI\model_weights\huggingface", "User")
[Environment]::SetEnvironmentVariable("MODELSCOPE_CACHE", "D:\AI_Lab\10_Local_AI\model_weights\modelscope", "User")
[Environment]::SetEnvironmentVariable("OLLAMA_MODELS", "D:\AI_Lab\10_Local_AI\model_weights\ollama", "User")
[Environment]::SetEnvironmentVariable("TORCH_HOME", "D:\AI_Lab\00_Scratch\_cache\torch", "User")
[Environment]::SetEnvironmentVariable("TORCHINDUCTOR_CACHE_DIR", "D:\AI_Lab\00_Scratch\_cache\torchinductor", "User")
[Environment]::SetEnvironmentVariable("PIP_CACHE_DIR", "D:\AI_Lab\00_Scratch\_cache\pip", "User")
# 注意：全局不设置 UV_CACHE_DIR（保持 C 盘默认以保障 C:\uv_envs 同盘 NTFS 硬链接）；
# 仅在 D:\AI_Lab\10_Local_AI\unsloth\.venv 建 D 盘环境时，于当前终端临时执行：
#   $env:UV_CACHE_DIR = "D:\AI_Lab\00_Scratch\_cache\uv"
```

---

## 三、大模型权重、ComfyUI 与游戏库避坑要点

1. **🚨 HF / Unsloth 符号链接防翻倍铁律**：HuggingFace `hub\snapshots\*.gguf` 是指向 `blobs\` 的符号链接，普通跨盘拷贝会解引用翻倍占空间！只做**同盘移动**，或用保留重解析点/整卷映像方式备份。重装后设回环境变量即可让 `ollama list` / LM Studio 秒认原模型。
2. **ComfyUI 公共权重共享配置**（写入 `D:\AI_Lab\20_AI_Media\comfyui\ComfyUI\extra_model_paths.yaml`）：
   ```yaml
   shared_comfy_models:
       base_path: D:/AI_Lab/10_Local_AI/model_weights/comfyui/
       checkpoints: checkpoints/
       loras: loras/
       vae: vae/
       controlnet: controlnet/
       clip: clip/
       diffusion_models: diffusion_models/
       text_encoders: text_encoders/
       clip_vision: clip_vision/
       upscale_models: upscale_models/
   ```
3. **Steam / WeGame 认亲与乱码目录强删**：
   - Steam 添加热库 `D:\Games\SteamLibrary` 与冷库 `H:\Games_Archive\SteamLibrary` → 验证完整性秒认；
   - 遇到编码损坏/无法常规删除的乱码目录，用 Windows 扩展路径强删（执行前先 `dir /x` 核对）：
     ```powershell
     cmd /c rd /s /q "\\?\D:\WeGameApps\<乱码目录名>"
     ```
   - **无云单机存档必保清单**（格盘/清游戏库前务必拷入 `H:\Backups\Game_Saves\`）：`SteamLibrary\steamapps\common\ARK\ShooterGame\Saved`（藏在游戏目录内）、`%APPDATA%\7DaysToDie`（藏在 C 盘 `Roaming`）、按需备 `Documents\Warcraft III` / `League of Legends`。

---

## 四、免重装合区前置体检与兜底备份模板

### 4.1 客观判定「免重装 vs 格盘重装」与删分区前指针排查
1. **查毒瘤内核驱动与流氓服务**：用 `Get-CimInstance Win32_SystemDriver` 与 `Win32_Service` 排查是否存在 360 / 驱动精灵等内核驱动或流氓服务——若为 0 则完全无需格盘重装；
2. **查 BitLocker 与虚拟内存**：确认 `manage-bde -status` 为关闭/已解密；查 `Win32_PageFileSetting` 确认待删分区无 `pagefile.sys`；
3. **查外部指针与隐藏用户数据**：确认分区工具本身未装在待删分区；卸第三方输入法前先切回「微软拼音」；逐项核查 Services、Env Vars、Startup、计划任务、任务栏固定 `.lnk`、`User Shell Folders`，以及藏在 `Program Files (x86)` 内的用户数据（微信 `xwechat_files`、浏览器 `User Data`、迅雷 `Profiles`、绿色便携工具配置）。

### 4.2 轻量安全快照脚本（重装/扩盘前只读导出）
```powershell
$DateTag   = Get-Date -Format "yyyyMMdd"
$BackupDir = "H:\Backups\OS_Snapshot_$DateTag\meta_and_envs"
New-Item -ItemType Directory -Path $BackupDir -Force | Out-Null

# 1. 激活信息、软件清单与环境变量只读快照（切勿直接导回旧环境变量）
cscript //nologo C:\Windows\System32\slmgr.vbs /dlv | Out-File "$BackupDir\windows_activation_slmgr.txt" -Encoding UTF8
winget export -o "$BackupDir\winget_apps.json" --accept-source-agreements
[Environment]::GetEnvironmentVariables("User")    | Out-File "$BackupDir\env_user.txt" -Encoding UTF8
[Environment]::GetEnvironmentVariables("Machine") | Out-File "$BackupDir\env_machine.txt" -Encoding UTF8

# 2. R 第三方包清单 + 实体副本（免重编译快恢，自动排除自带基础包）
$EnvOut = Join-Path $BackupDir "envs_snapshot"
New-Item -ItemType Directory -Path $EnvOut -Force | Out-Null
$rscript = (Get-Command Rscript -ErrorAction SilentlyContinue).Source
if ($rscript) {
    $rOutFwd = ($EnvOut -replace '\\', '/')
    & $rscript -e "ip <- as.data.frame(installed.packages()[, c('Package','Version','Priority','LibPath')]); write.csv(ip, '$rOutFwd/r_packages_full.csv', row.names=FALSE); writeLines(unique(ip[['Package']][is.na(ip[['Priority']])]), '$rOutFwd/r_third_party_pkgs.txt')"
    $rLibDst = Join-Path $EnvOut "r_third_party_library"
    New-Item -ItemType Directory -Path $rLibDst -Force | Out-Null
    $thirdParty = Get-Content "$EnvOut\r_third_party_pkgs.txt" -ErrorAction SilentlyContinue | Where-Object { $_ -ne 'translations' }
    foreach ($libRoot in @((Join-Path (Split-Path (Split-Path $rscript -Parent) -Parent) "library"), "$env:LOCALAPPDATA\R\win-library")) {
        if (-not (Test-Path $libRoot)) { continue }
        Get-ChildItem $libRoot -Directory -ErrorAction SilentlyContinue | ForEach-Object {
            $base = if (Test-Path (Join-Path $_.FullName "DESCRIPTION")) { $libRoot } else { $_.FullName }
            foreach ($pkg in $thirdParty) {
                $srcPkg = Join-Path $base $pkg
                if (Test-Path $srcPkg) { robocopy $srcPkg (Join-Path $rLibDst $pkg) /E /XJ /R:1 /W:1 /NFL /NDL /NJH /NJS | Out-Null }
            }
        }
    }
}

# 3. AGY 与 DSH 重绑前轻量备份（执行前必须托盘彻底退出两者；严禁上传公网盘）
$AgOut = Join-Path $BackupDir "agents_light_backup"
New-Item -ItemType Directory -Path "$AgOut\agy\projects", "$AgOut\dsh\storages" -Force | Out-Null
if (Test-Path "$env:USERPROFILE\.gemini\config\projects") { robocopy "$env:USERPROFILE\.gemini\config\projects" "$AgOut\agy\projects" /E /R:1 /W:1 /NFL /NDL /NJH /NJS | Out-Null }
if (Test-Path "$env:APPDATA\Antigravity\app_storage.json") { Copy-Item "$env:APPDATA\Antigravity\app_storage.json" "$AgOut\agy\" -Force }
if (Test-Path "$env:USERPROFILE\.dsh\sessions") { robocopy "$env:USERPROFILE\.dsh\sessions" "$AgOut\dsh\sessions" /E /R:1 /W:1 /MT:8 /NFL /NDL /NJH /NJS | Out-Null }
if (Test-Path "$env:USERPROFILE\.dsh\storages\workspace.json") { Copy-Item "$env:USERPROFILE\.dsh\storages\workspace.json" "$AgOut\dsh\storages\" -Force }
```

### 4.3 整卷兜底备份与日常工作区容灾镜像命令
```powershell
# 整卷文件级兜底（管理员 PowerShell；核对日志末尾 Failed = 0）
robocopy "D:\" "H:\Backups\Full_Backup_YYYYMMDD\Old_D_Full" /E /COPY:DAT /XJ /B /R:2 /W:2 /MT:8 `
    /XD '$RECYCLE.BIN' 'System Volume Information' 'WindowsApps' 'DeliveryOptimization' `
    /XF pagefile.sys swapfile.sys DumpStack.log DumpStack.log.tmp `
    /LOG:"H:\Backups\Full_Backup_YYYYMMDD\robocopy_D.log" /NFL /NDL

# C 盘整盘保险：用傲梅分区备份 (.adi) 或微软 Disk2vhd（勾选 Use Vhdx + Use Volume Shadow Copy）

# 日常工作区轻量容灾镜像（排除大底表/构建产物，仅镜像 <=50MB 资产）
robocopy D:\Workspace H:\Backups\Workspace_Mirror /E /XD data data_exports _local_assets _worktrees release node_modules __pycache__ .venv envs /XF *.csv *.parquet *.rds *.pkl *.exe /MAX:52428800 /R:1 /W:1
```

---

## 五、无损迁移非系统卷 + Win11 原生绕开 WinRE 扩 C 盘黄金剧本

### 5.1 释放旧数据盘占用并带 ACL 克隆到新卷
1. **移走分页文件并停服务**：`sysdm.cpl` → 虚拟内存将待迁盘设为「无分页文件」、`C:` 设「系统管理的大小」；切回「微软拼音」；退出目标盘所有托盘软件；查出并暂停指向该盘的 Running 服务（`Get-CimInstance Win32_Service | Where-Object { $_.PathName -match '(?i)D:\\' -and $_.State -eq 'Running' }`）与相关计划任务 → **重启一次释放 `pagefile.sys`**。
2. **重启门禁 + 带 ACL 克隆（管理员 PowerShell）**：
   ```powershell
   Test-Path "D:\pagefile.sys"   # 必须为 False
   Get-CimInstance Win32_Service | Where-Object { $_.PathName -match '(?i)D:\\' -and $_.State -eq 'Running' } # 必须为空

   robocopy "D:\" "M:\" /E /COPYALL /DCOPY:DAT /XJ /B /R:2 /W:2 /MT:16 `
       /XD '$RECYCLE.BIN' 'System Volume Information' 'WindowsApps' 'DeliveryOptimization' `
       /XF pagefile.sys swapfile.sys DumpStack.log DumpStack.log.tmp `
       /LOG:"H:\Backups\clone_D_to_M.log" /NFL /NDL
   ```
   - **🚨 强门禁**：日志末尾 **`Failed` 必须为 `0`**，核验隐藏用户目录完好后再对调盘符（旧盘改 `Z:` 留观数日、新盘改 `D:` 接管）。

### 5.2 微软原生绕开中间卡位 Recovery 分区无损扩 C 盘 + 尾部重建 1GB WinRE
> 适用场景：GPT 磁盘上分区顺序为 `EFI → MSR → C: → Recovery(卡位) → Z:(待合并旧区)`。动手前**务必核对 `list disk` 与 `list partition` 的精确容量，严禁选错盘！**

```powershell
# 1. 核对 Z: 零占用，关闭 WinRE 使 winre.wim 自动退回 C:\Windows\System32\Recovery\
Get-CimInstance Win32_Service | Where-Object { $_.PathName -match '(?i)Z:\\' -and $_.State -eq 'Running' } # 必须为空
Get-Process | Where-Object { $_.Path -match '(?i)^Z:\\' } # 必须为空

reagentc /disable
# 强门禁：必须确认 Winre.wim 存在且体积 > 300 MB，才允许进 diskpart！
Get-Item -Force "C:\Windows\System32\Recovery\Winre.wim" | Select-Object FullName, @{N='SizeMB';E={[math]::Round($_.Length/1MB,1)}}
```

```text
# 2. diskpart 删旧分区与卡位 Recovery → 扩 C → 盘尾重建 1024 MB WinRE
diskpart
list disk
select disk <目标系统盘编号>          # 必须核对精确容量！
list partition                        # 核对 C:、卡位 Recovery、Z: 的分区编号

select partition <Z分区号>
delete partition override

select partition <旧Recovery分区号>
delete partition override

select partition <C分区号>
extend                                # 无损吞并全部右侧未分配空间
shrink desired=1024 minimum=1024      # 盘尾腾出 1024 MB 给新版 WinRE

create partition primary
format quick fs=ntfs label="Recovery"
set id="de94bba4-06d1-4d40-a16a-bfd50179d6ac"
gpt attributes=0x8000000000000001
exit
```

```powershell
# 3. 重启启用 WinRE 并验收
reagentc /enable
reagentc /info   # 验收：Windows RE status = Enabled，位于新 Recovery 分区
Get-Volume | Where-Object { $_.DriveLetter } | Sort-Object DriveLetter | Format-Table DriveLetter, FileSystemLabel, @{N='SizeGB';E={[math]::Round($_.Size/1GB,2)}}, @{N='FreeGB';E={[math]::Round($_.SizeRemaining/1GB,2)}} -AutoSize
```

4. **切回分页文件**：`sysdm.cpl` 将虚拟内存改回 `C:` 系统管理大小（或 16G~64G）、其余盘设无分页文件并重启，消除 `volmgr 46` 转储日志。
5. *若退回格盘重装 Win11*：选盘界面严格按精确容量只删系统盘分区，提前备好离线网卡驱动并注意 Win11 OOBE 账户名一致性。

---

## 六、日常低负担维护节律

| 频率 | 3~5 分钟动作 |
|---|---|
| **每周** | 写完的个人代码 `git push`；重要 ComfyUI 工作流存 `.json` |
| **每月** | 清 `00_Inbox\` 与 `D:\AI_Lab\00_Scratch\`；AI 视频成品从 `renders\` 转 `H:\Storage\Media\AI_Videos\`；按需 `uv cache clean` |
| **每季度** | 跑一次 `Workspace_Mirror` 轻容灾镜像；不玩的 Steam 游戏搬去 `H:\Games_Archive\` |
