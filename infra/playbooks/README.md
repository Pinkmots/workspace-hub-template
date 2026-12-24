# 可复用关键剧本索引（换机 / 重装 / 灾备专用）

> 本目录受根目录 `.aiignore` 屏蔽，日常零上下文开销；未来整理新电脑、重装 Windows、扩 C 盘或迁移 AGY / DSH 时，直接把对应剧本喂给 AI 按当下软件版本生成步骤执行即可。

| 遇到场景 | 喂给 AI 的剧本 |
|---|---|
| Win11 免重装绕开 WinRE 扩 C 盘 / 多盘骨架与环境变量 / 整卷兜底备份 | [Win11免重装扩C盘与多盘AI_Lab骨架.md](./Win11免重装扩C盘与多盘AI_Lab骨架.md) |
| 独显 NVIDIA CUDA + PyTorch GPU + `uv` 虚拟环境 + R `4.5.x` 重建与 `uls`/`uact` Profile | [独显CUDA与uv_R编程环境重建.md](./独显CUDA与uv_R编程环境重建.md) |
| Antigravity (`agy`) 重装全量保存与无损复原（DPAPI / SQLite WAL / 计划任务 SID） | [Antigravity重装全量保存与复原.md](./Antigravity重装全量保存与复原.md) |
| DeepSeek Harness (`dsh`) 重装全量恢复 + 工作区与会话四阶段原子重绑源码原理 | [DSH重装恢复与工作区原子重绑.md](./DSH重装恢复与工作区原子重绑.md) |
