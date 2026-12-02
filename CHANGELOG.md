# Changelog

## Xver 1.0.2 - 2026-12-03

### Changed

- 语气映射支持逐行格式：`QQ号 描述`，一行一条，也兼容竖线/冒号分隔和 `#` 注释；JSON 格式仍可用。

## Xver 1.0.1 - 2026-12-03

### Changed

- 移除指令，改为纯配置：语气映射直接填在 WebUI 配置的 JSON 里。

## Xver 1.0.0 - 2026-12-03

### Added

- 按 QQ 号映射语气描述，触发 LLM 时追加到 system prompt。
