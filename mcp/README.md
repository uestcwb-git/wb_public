# CST Studio Suite MCP 与 Skills 备份

本目录保存两个社区开源 CST 自动化项目的 MCP 服务源码副本，配套 Skill 副本位于上级 `skills/` 目录（`cst-simulation-workflow`、`cst-runtime-cli`）。

## 来源与许可

| 目录 | 上游仓库 | 许可 | 功能 |
|---|---|---|---|
| `ismailakdag-cst-studio-mcp/` | https://github.com/ismailakdag/cst-studio-mcp | AGPL-3.0-or-later（保留原 LICENSE / NOTICE） | 192 工具，CST 2024–2026，Python API + VBA 历史树 |
| `CAE-Agent-Hub-CST/` | https://github.com/Cai-aa/CAE-Agent-Hub（仅 `MCP/CST` 与 `Skill/CST` 部分） | MIT（保留原 LICENSE-CAE-Agent-Hub） | 51 工具，3D 全波 + Design Studio / Schematic 场路联合、扫参、Touchstone 导出 |
| `../skills/cst-simulation-workflow/` | Cai-aa/CAE-Agent-Hub `Skill/CST` | MIT | 仿真工作流与决策层 Skill |
| `../skills/cst-runtime-cli/` | Cai-aa/CAE-Agent-Hub vendored `cst-runtime-cli` | 见原目录许可 | CLI/runtime 快捷工作流 Skill |

再分发保留了上游版权与许可文件；修改或商用请遵守对应许可条款（尤其 AGPL-3.0 的开源义务）。

## 本机运行环境

- CST Studio Suite 2024：`C:\Program Files (x86)\CST Studio Suite 2024`
- Python 3.11（CST 2024 的 `_cst_interface` 最高支持 cp311，MCP 库要求 >=3.10）
- 依赖：`mcp>=1.29,<3`、`anyio>=4.5`、`jsonschema>=4.20`
- 两个服务经 stdio `initialize` / `tools/list` 与只读探测验证通过：192 工具 + 51 工具，`cst.interface` 与 `cst.results` 均可导入

## 配置示例

见 `mcp-config-example.json`。默认 `CST_CONNECT_MODE=manual`（不自动启动 CST），业务连接前先检查当前项目状态。

## 安全说明

- `ismailakdag-cst-studio-mcp` 的原始 VBA 执行工具需显式设置 `CST_ALLOW_RAW_VBA=1` 才会开放，默认关闭。
- 两个服务默认以手动模式运行，不自动启动求解器；运行长求解前先保存工程并核验结果树/导出文件。
