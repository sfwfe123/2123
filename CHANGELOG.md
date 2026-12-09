# Changelog

## 0.1.1

- 修复：IMPORTANT 行正则 `[^\r\n]*` 在单行 JSON 快照里会一路匹配到文件末尾，补空格后吞掉后续 JSON 结构，产出无法解析的快照。改为在第一个反斜杠转义处停止。
- 新增：`ProductConfigTarget` 写盘前做 `json.loads` 校验，改完不合法就报错不写。
- 新增：watcher 处理前预检 JSON 合法性，写后被主进程覆盖则恢复原文并重试。
- 新增：`write_atomic` 在 Windows 文件被占用（`WinError 5`）时回退等长原地写。
- 测试：29 项，含正则回归与并发写入回滚。

## 0.1.0

- 首个版本：扫描 / 改写 / 校验 / 还原 WorkBuddy 的 product-config 快照、人格文件与 customPrompt。
- 常驻 watcher 抢占新生成的快照，支持开机自启。