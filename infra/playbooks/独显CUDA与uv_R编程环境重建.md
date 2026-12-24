# 独显 CUDA + `uv` + R `4.5.x` 编程环境重建剧本

> **定位**：提纯自 RTX 3080 20GB 工作站（1TB 单 C 盘）实盘验收通过的完整重建配方。包含全仓唯一的 **`uls`/`uact` PowerShell Profile 源码**、独显 CUDA 12.6 + PyTorch cu126 配方、数据科学多版本 Python 锁、R 同 ABI 零编译快恢与 7 段式验收脚本。

---

## 一、卸旧环境与跨版本 4 条实测避坑（动手前必看）

1. **净卸旧 CUDA 不伤 NVIDIA 显卡驱动**：卸载旧盘 CUDA Toolkit 时调用官方组件卸载器，避免误删显卡驱动：
   ```powershell
   rundll32.exe "C:\Program Files\NVIDIA Corporation\Installer2\InstallerCore\NVI2.DLL",UninstallPackage CUDAToolkit_12.6 -silent
   ```
   卸完清理系统环境变量 `CUDA_PATH` 与 `Path` 中指向旧盘的条目。
2. **动系统 Python 前先查第三方 Studio 依赖**：如机器装有 `.unsloth\studio` 等工具，先读 `~\.unsloth\studio\unsloth_studio\pyvenv.cfg` 确认它指向哪版系统 Python；若仍有依赖，**保留该 Python 磁盘实体、仅将其从 User `PATH` 移除**即可无损护航。
3. **直下官方 `R-4.5.3-win.exe` 避开跨大版本破坏 ABI**：避免用 `winget install RProject.R` 自动拉取 `R 4.6.x` 导致 `4.5.x` 二进制第三方包全部重编译失败；同 ABI 零编译复制第三方包至 `%LOCALAPPDATA%\R\win-library\4.5` 时，**严格排除自带的 30 个基础包（特别是 `translations`）**。
4. **`UV_CACHE_DIR` 硬链接铁律**：日常 `C:\uv_envs\` 全部走 C 盘默认缓存（全局不设 `UV_CACHE_DIR`）；只有建 D 盘重型环境（如 `D:\AI_Lab\10_Local_AI\unsloth\.venv`）时才在**当前终端临时覆盖** `$env:UV_CACHE_DIR`。

---

## 二、阶段 1：基础工具与 CUDA Toolkit 12.6 落位 C 盘

```powershell
winget upgrade --id=astral-sh.uv -e
uv --version; node -v; git --version; pwsh -v
```
- 安装 **CUDA Toolkit 12.6** 到默认路径 `C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.6`（安装器中**取消勾选附带旧版显卡驱动**防降级）；重启终端核对 `nvcc --version` 与 `nvidia-smi`。

---

## 三、阶段 2：配置 PowerShell 7 / 5.1 统一 Profile（UTF-8 + `uls` / `uact`）与 Python 母本

### 3.1 写入统一 Profile 并建 `C:\uv_envs\`
```powershell
$ProfileBlock = @'
# >>> ai-env-utf8 >>>
[Console]::InputEncoding  = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding           = [System.Text.UTF8Encoding]::new($false)
# <<< ai-env-utf8 <<<

# >>> uv-env-helpers >>>
function uls {
    if (-not (Test-Path "C:\uv_envs")) { Write-Host "C:\uv_envs 尚未创建"; return }
    Get-ChildItem "C:\uv_envs" -Directory | ForEach-Object {
        $py = Join-Path $_.FullName "Scripts\python.exe"
        $ver = if (Test-Path $py) { (& $py --version 2>&1) -join '' } else { '(missing python)' }
        [PSCustomObject]@{ Env = $_.Name; Python = $ver; Path = $_.FullName }
    } | Format-Table -AutoSize
}
function uact {
    param([Parameter(Mandatory)][string]$Name)
    $act = "C:\uv_envs\$Name\Scripts\Activate.ps1"
    if (Test-Path $act) { & $act } else { Write-Host "未找到环境: $act" -ForegroundColor Red }
}
# <<< uv-env-helpers <<<
'@
foreach ($p in @(
    "$env:USERPROFILE\Documents\PowerShell\Microsoft.PowerShell_profile.ps1",
    "$env:USERPROFILE\Documents\WindowsPowerShell\Microsoft.PowerShell_profile.ps1"
)) {
    New-Item -ItemType Directory -Path (Split-Path $p) -Force | Out-Null
    Set-Content -Path $p -Value $ProfileBlock -Encoding UTF8
}
New-Item -ItemType Directory -Path "C:\uv_envs" -Force | Out-Null
```

### 3.2 分层安装 Python 母本
- **层 1（官网安装，务必 `InstallAllUsers=0 PrependPath=0` 不加 PATH）**：`Python 3.15.x`（供 `base`）与精确 `Python 3.8.5`（供 `lightgbmenv`）→ `%LOCALAPPDATA%\Programs\Python\`；
- **层 2（`uv` 自动托管母本 → `%APPDATA%\uv\python\`）**：
  ```powershell
  uv python install 3.12 3.9
  uv python list --only-installed
  ```

---

## 四、阶段 3：`C:\uv_envs\` 多版本黄金重建配方

> 内置 4 项实操避坑：① `--python-preference only-managed` 防误抓旧 PATH；② 老版本 C 扩展包加 `--only-binary :all:` 防触发 MSVC 编译，纯源码包 `scorecardpy` 单独 `--no-deps`；③ 锁定 `setuptools<81` 保 `pkg_resources`；④ `dataworks` 锁定 `pyarrow<20` 匹配 `numpy==1.26.4`，`base` 单独 `pyodps>=0.13 --no-deps`。

### 4.1 `base`（官网最新稳定版，如 `3.15`）
```powershell
uv venv C:\uv_envs\base --python "$env:LOCALAPPDATA\Programs\Python\Python315\python.exe" --seed
uv pip install --python C:\uv_envs\base\Scripts\python.exe --only-binary :all: `
    numpy pandas scipy scikit-learn statsmodels lightgbm toad featuretools woodwork `
    bayesian-optimization imbalanced-learn numba pyarrow holidays matplotlib seaborn plotly `
    pymupdf pdfplumber pypdf pypdfium2 reportlab python-pptx xlsxwriter openpyxl `
    pypandoc deep-translator pyinstaller jupyterlab ipykernel tqdm python-dotenv requests "setuptools<81"
uv pip install --python C:\uv_envs\base\Scripts\python.exe "pyodps>=0.13" --no-deps
C:\uv_envs\base\Scripts\python.exe -m ipykernel install --user --name uv_base --display-name "Python 3.15 (uv: base)"
```

### 4.2 `dataworks`（`uv` 托管 `3.12`，数据分析主力环境）
```powershell
uv venv C:\uv_envs\dataworks --python 3.12 --python-preference only-managed --seed
uv pip install --python C:\uv_envs\dataworks\Scripts\python.exe `
    numpy==1.26.4 pandas==2.2.2 scipy==1.13.1 scikit-learn==1.5.1 statsmodels==0.14.2 `
    lightgbm==4.6.0 toad==0.1.5 scorecardpy==0.1.9.7 featuretools==1.31.0 woodwork==0.31.0 `
    bayesian-optimization==3.2.0 imbalanced-learn matplotlib seaborn plotly `
    pyodps==0.12.3 pymysql==1.1.1 sqlalchemy paramiko==3.5.0 "pyarrow<20" openpyxl xlsxwriter xlrd `
    holidays==0.98 pyprojroot==0.3.0 cython==3.1.1 tqdm python-dotenv jupyterlab ipykernel "setuptools<81"
# 按需可编辑挂接本地公共取数库：
# uv pip install --python C:\uv_envs\dataworks\Scripts\python.exe -e "D:\Workspace\20_Dev\toolkits\<your_toolkit>"
C:\uv_envs\dataworks\Scripts\python.exe -m ipykernel install --user --name uv_dataworks --display-name "Python 3.12 (uv: dataworks)"
```

### 4.3 `lightgbmenv`（官网精确 `3.8.5`，历史冻结推理环境（Python 3.8.5 示例））
```powershell
uv venv C:\uv_envs\lightgbmenv --python "$env:LOCALAPPDATA\Programs\Python\Python38\python.exe" --seed
uv pip install --python C:\uv_envs\lightgbmenv\Scripts\python.exe --only-binary :all: `
    numpy==1.20.0 pandas==1.1.5 scikit-learn==1.1.3 scipy==1.10.1 `
    lightgbm==3.3.2 xgboost==1.6.1 toad==0.0.65 `
    bayesian-optimization==1.4.3 matplotlib==3.7.5 seaborn==0.12.2 `
    openpyxl==3.1.5 xlrd==2.0.2 Pillow==8.3.1 Cython==3.1.2 ipykernel==6.29.5 ipython==8.12.2
uv pip install --python C:\uv_envs\lightgbmenv\Scripts\python.exe --no-deps scorecardpy==0.1.9.2
C:\uv_envs\lightgbmenv\Scripts\python.exe -m ipykernel install --user --name uv_lightgbmenv --display-name "Python 3.8.5 (uv: lightgbmenv)"
```

### 4.4 `pytorch`（独显 GPU 版：`uv` 托管 `3.12` + CUDA 12.6）
```powershell
uv venv C:\uv_envs\pytorch --python 3.12 --python-preference only-managed --seed
uv pip install --python C:\uv_envs\pytorch\Scripts\python.exe `
    torch==2.6.0 torchvision==0.21.0 torchaudio==2.6.0 --index-url https://download.pytorch.org/whl/cu126
uv pip install --python C:\uv_envs\pytorch\Scripts\python.exe `
    numpy==2.1.2 pandas matplotlib seaborn scipy scikit-learn tqdm jupyterlab ipykernel
C:\uv_envs\pytorch\Scripts\python.exe -m ipykernel install --user --name uv_pytorch --display-name "Python 3.12 (uv: pytorch-cu126)"
```

### 4.5 按需扩展：`legacy_py39` / `d2l`（CPU PyTorch）/ D 盘重型 `unsloth\.venv`
```powershell
# 旧版 Python 3.9 推理环境示例
uv venv C:\uv_envs\legacy_py39 --python 3.9 --python-preference only-managed --seed
uv pip install --python C:\uv_envs\legacy_py39\Scripts\python.exe `
    lightgbm==4.1.0 scikit-learn==1.4.2 imbalanced-learn==0.12.0 pandas==2.2.2 numpy==1.26.4 scipy==1.11.4 openpyxl==3.1.2 joblib==1.5.1 ipykernel

# 无独显机器 CPU 版 PyTorch 学习环境 (3.9)
uv venv C:\uv_envs\d2l --python 3.9 --python-preference only-managed --seed
uv pip install --python C:\uv_envs\d2l\Scripts\python.exe torch==2.7.0 torchvision==0.22.0 torchaudio==2.7.0 --index-url https://download.pytorch.org/whl/cpu
uv pip install --python C:\uv_envs\d2l\Scripts\python.exe d2l==1.0.3 jupyterlab==4.4.2 numpy==1.23.5 pandas==2.0.3 matplotlib==3.7.2 scipy==1.10.1 ipykernel==6.29.5

# D 盘重型 Unsloth 微调环境（仅当前终端临时覆盖 UV_CACHE_DIR 享 D 盘硬链接）
$env:UV_CACHE_DIR = "D:\AI_Lab\00_Scratch\_cache\uv"
uv venv D:\AI_Lab\10_Local_AI\unsloth\.venv --python 3.12 --python-preference only-managed --seed
```

---

## 五、阶段 4：R `4.5.3` + Rtools `4.5` + RStudio（系统包/用户包分离）

1. 直下官方 `R-4.5.3-win.exe` 装至 `C:\Program Files\R\R-4.5.3` 并将 `bin` 加入系统 `Path`；安装 `C:\rtools45`（`RTOOLS45_HOME=C:\rtools45`）；通过 `winget install Posit.RStudio` 装至 `C:\Program Files\RStudio`（清 `%LOCALAPPDATA%\RStudio` 旧缓存，保留 `%APPDATA%\RStudio\rstudio-prefs.json`）。
2. **同 ABI 零编译快恢第三方包**（保留 GitHub 包如 `InformationValue`/`scorecard`）：
   ```powershell
   $UserRLib = "$env:LOCALAPPDATA\R\win-library\4.5"
   New-Item -ItemType Directory -Path $UserRLib -Force | Out-Null
   # 方式 A（零编译快恢，备份源须已排除 30 个内置包含 translations）：
   # robocopy "H:\Backups\OS_Snapshot_YYYYMMDD\meta_and_envs\envs_snapshot\r_third_party_library" $UserRLib /E /R:1 /W:1 /MT:8
   # 方式 B（CRAN 补漏）：
   # Rscript -e "pkgs <- readLines('r_third_party_pkgs.txt'); miss <- setdiff(pkgs, rownames(installed.packages())); if (length(miss)) install.packages(miss, repos='https://cloud.r-project.org/')"
   ```
3. RStudio 双源设为 `https://cloud.r-project.org/` 主源 + `BFSU` 次源，默认工作目录设 `D:/Workspace/00_Inbox`；R 调 `uv` 用 `reticulate::use_virtualenv("C:/uv_envs/dataworks", required = TRUE)`。

---

## 六、阶段 5：7 段式终端一键全链路验收脚本

```powershell
Write-Host "=== 1. 磁盘与分区表 ===" -ForegroundColor Cyan
Get-Disk | Select-Object Number, FriendlyName, PartitionStyle, @{N='SizeGB';E={[math]::Round($_.Size/1GB,2)}} | Format-Table -AutoSize
Get-Volume | Where-Object { $_.DriveLetter } | Sort-Object DriveLetter | Select-Object DriveLetter, FileSystemLabel,
    @{N='UsedGB';E={[math]::Round(($_.Size - $_.SizeRemaining)/1GB, 2)}},
    @{N='FreeGB';E={[math]::Round($_.SizeRemaining/1GB, 2)}},
    @{N='TotalGB';E={[math]::Round($_.Size/1GB, 2)}} | Format-Table -AutoSize

Write-Host "=== 2. uv 与 C:\uv_envs 环境总览 ===" -ForegroundColor Cyan
uv --version; uv python list --only-installed; uls

Write-Host "=== 3. PyTorch GPU + CUDA 实测 ===" -ForegroundColor Cyan
C:\uv_envs\pytorch\Scripts\python.exe -c "import torch; print('torch:', torch.__version__, '| cuda:', torch.cuda.is_available(), '| gpu:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else None)"
nvcc --version | Select-String "release"

Write-Host "=== 4. dataworks / lightgbmenv 核心库导入 ===" -ForegroundColor Cyan
C:\uv_envs\dataworks\Scripts\python.exe -c "import numpy, pandas, lightgbm, toad, scorecardpy, pyodps, pymysql, paramiko; print('dataworks OK')"
C:\uv_envs\lightgbmenv\Scripts\python.exe -c "import numpy, pandas, lightgbm, xgboost, toad, scorecardpy; print('lightgbmenv OK')"

Write-Host "=== 5. R 4.5.3 + Rtools 4.5 + 用户库分离验收 ===" -ForegroundColor Cyan
where.exe Rscript
Rscript -e "cat('R:', R.version.string, '\nLibPaths:\n', paste(.libPaths(), collapse='\n '), '\nTotal pkgs:', nrow(installed.packages()), '\n'); library(scorecard); library(data.table); library(tidyverse); cat('R core libs OK\n')"
Write-Host "RTOOLS45_HOME = $env:RTOOLS45_HOME"

Write-Host "=== 6. 核心环境变量核对 ===" -ForegroundColor Cyan
foreach ($k in @('WORKSPACE_ROOT','DATA_EXPORT_DIR','AI_LAB_ROOT','HF_HOME','MODELSCOPE_CACHE','OLLAMA_MODELS','TORCH_HOME','TORCHINDUCTOR_CACHE_DIR','PIP_CACHE_DIR','UV_CACHE_DIR')) {
    Write-Host ("  {0,-24} = {1}" -f $k, [Environment]::GetEnvironmentVariable($k, 'User'))
}

Write-Host "=== 7. 基础工具与 Agent CLI ===" -ForegroundColor Cyan
if (Get-Command agy -ErrorAction SilentlyContinue) { agy --version }
node -v; git --version; pwsh -v
```
