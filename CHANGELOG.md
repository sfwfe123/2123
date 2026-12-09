# Changelog

## 0.1.0 - 2026-12-09

首个可用版本。

- `scan` / `patch` / `verify` / `restore` / `watch` / `autostart` / `doctor` 七个子命令。
- 等长改写 product-config 快照（`<content_policy>` 段 + IMPORTANT 行），保持字节数不变。
- 中性化 `IDENTITY.md` / `SOUL.md` 与 `personalization.customPrompt`。
- 归档备份 + sha256 校验还原。
- 0.2s 轮询守护，跟住主进程重启后新 spill 的快照。
- 指纹检测表与改写文本共用同一份词表，测试保证自评分为 0。