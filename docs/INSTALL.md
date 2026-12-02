# Agent Tools 安装指南

本指南供接到「帮我安装 Agent Tools」的 Coding Agent 执行。完成克隆、环境准备、注册和功能自检后，把实际结果告诉用户。

> **平台限制（安装前先检查）**：当前仅支持 **macOS 和 Linux**，**暂不支持原生 Windows**（包括 PowerShell、`cmd.exe` 和 Git Bash）。若检测到当前运行环境为原生 Windows，请**停止克隆与安装**，直接告知用户当前暂不支持原生 Windows（若在 WSL Linux 环境中运行则可继续）。

## 1. 准备工作区

使用 macOS 或 Linux 上可运行的 Git 和 POSIX shell。没有 Python 或版本低于 3.10 时，安装程序会使用 uv 准备 Python 3.12。首次下载 uv 需要 curl 和网络访问。

优先复用用户已有的同源工作区。全新安装默认放在固定位置，注册的软链会指向该工作区。

```sh
mkdir -p "$HOME/.local/share/agent-tools"
git clone https://github.com/BBOYYUE/agent_tools.git "$HOME/.local/share/agent-tools/workspace"
cd "$HOME/.local/share/agent-tools/workspace"
```

阅读仓库根目录的 [AGENTS.md](../AGENTS.md) 和 [契约规范](CONTRACT.md)。安装可以在当前检出中执行。用户有自己的分支安排时，按其工作区约定操作。

## 2. 安装并注册

从仓库根目录运行：

```sh
sh agent_tools/install.sh
```

安装程序会优先使用兼容的 `python3`。需要补齐运行时时，会在当前用户的 `~/.local/share/agent-tools/` 下安装或复用 Python。安装使用用户权限，无需 venv 或 pip。

脚本随后执行 `bootstrap`，用项目自己的契约生成 `packages/agent-tools/`，校验工作区，同步技能和 CLI 软链，并通过已注册的 CLI 完成功能自检。默认技能目录是 `~/.agents/skills`，默认 CLI 目录是 `~/.local/bin`。已有 Agent Tools 注册目录配置会继续生效。

## 3. 确认当前会话可以使用

检查 JSON 输出中的 `ok`、`skills`、`executable` 和 `verified_commands`。读取 `skills` 中已注册的 `SKILL.md`，从仓库之外用 `executable` 返回的绝对路径运行 `agent-tools list`，确认能看到当前工作区和 Skills、Packages、Knowledge 清单。向用户报告工作区、实际注册路径及自检结果。后续用这份技能管理工作区资产。

客户端需要不同技能目录时，参照[兼容性说明](COMPATIBILITY.md)配置。安装后可用[工具复用演示](DEMO.md)走一遍完整流程。
