# AGENTS.md — Agent 接入与维护操作手册

本仓库由框架层与用户资产层严格分离组成。任何 AI Agent 在接入、新增或维护知识（Skills/Knowledge）与工具包（Packages）时，必须严格遵守本文件与 [docs/CONTRACT.md](docs/CONTRACT.md)。

## 1. 本项目贡献的目录与分支约定

下表的分支归属用于向本项目贡献框架或维护我们自己的资产。安装者自行决定工作区的 Git 分支安排。

| 区域 | 路径 | 归属分支 | 说明 |
|---|---|---|---|
| **框架层** | `agent_tools/`、`docs/`、`tests/`、`AGENTS.md`、`README.md`、`.gitignore` | `main` | 发现、校验、脚手架与注册同步引擎。新增个人工具或技能时**禁止修改框架层文件**。 |
| **纯知识技能** | `skills/<id>/SKILL.md`（可选 `references/*.md`） | 用户/团队分支 | 仅放编码规范、架构约定与领域知识，**不含可执行工具**。 |
| **独立工具包** | `packages/<id>/{toolpack.json, SKILL.md, bin/<cli>, scripts/...}` | 用户/团队分支 | 每个工具包**自带** `SKILL.md` 使用说明，**不要把工具说明拆到 `skills/` 下**，框架也**不自动生成隐藏技能文件**。 |
| **补充知识** | `knowledge/**/*.md` | 用户/团队分支 | 日常排障记录与业务笔记（纯 GFM Markdown，兼容 Obsidian）。 |

- 在本项目维护我们自己的资产前，先运行 `git branch --show-current` 确认分支，并按表中的归属安排切换。框架升级在 `main` 上维护。

---

## 2. 标准维护工作流（Agent 执行SOP）

### 首次接入本机

1. 按[安装指南](docs/INSTALL.md)把仓库克隆到本机固定目录，或复用同源工作区。进入仓库后阅读本文件和[契约规范](docs/CONTRACT.md)。
2. 用户指定工作分支时，在安装前切换到该分支。其余情况使用当前检出。
3. macOS、Linux 或 Windows Git Bash 运行 `sh agent_tools/install.sh`；Windows PowerShell 运行 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File agent_tools/install.ps1`。安装器准备 Python 运行时，再执行 `bootstrap`，用标准脚手架创建 `packages/agent-tools/`，校验工作区，按现有配置注册包内 `SKILL.md` 和 `agent-tools` CLI，并通过注册的绝对路径进行自检。
4. 检查输出的 `ok`、`skills` 和 `executable`。当前会话可直接读取技能并使用该 CLI 路径。遇到注册冲突时先查看输出所指向的文件或软链。

### 场景 A：新增一个领域/技术栈规范（Skill）

1. 使用框架脚手架生成标准目录（`<id>` 仅限小写字母、数字和连字符）：
   ```sh
   python3 -B -m agent_tools init-skill <id> \
     --description "一句话说明何时触发此技能（常驻 L0 摘要）" \
     --business-lines "业务线A,业务线B" \
     --tech-stacks "语言,框架"
   ```
2. 编辑 `skills/<id>/SKILL.md`（长篇细节拆入 `skills/<id>/references/*.md`，用标准相对路径 `[说明](references/xxx.md)` 引用，**禁用 `[[WikiLinks]]`**）。
3. 执行校验与软链同步：
   ```sh
   python3 -B -m agent_tools validate
   python3 -B -m agent_tools sync
   ```

### 场景 B：新增或迁移一个独立工具包（Package）

1. 使用框架脚手架生成完整契约骨架：
   ```sh
   python3 -B -m agent_tools init-package <id> \
     --title "工具显示标题" \
     --description "一句话说明工具用途与边界" \
     --business-lines "业务线A" \
     --tech-stacks "语言,框架"
   ```
2. 实现工具逻辑并遵守以下 **3 条硬契约**：
   - **`packages/<id>/toolpack.json`**：声明 `id`（须与目录名一致）、`title`、`description`、`business_lines`、`tech_stacks`、`cli`（`command`、`bin`、`help`）及 `tools` 子命令列表。
   - **`packages/<id>/SKILL.md`**：工具唯一的 Agent 使用说明文件（`name` 必须等于 `<id>`）。写明适用场景、子命令职责概览，以及运行 `<command> <subcommand> --help` 确认精确参数的指引；**不要在 `SKILL.md` 硬抄容易过期的完整参数表**，详细参数定义统一由 CLI `--help` 提供。
   - **`packages/<id>/bin/<command>`**：可执行入口（`chmod +x`），由于会被软链到 `~/.local/bin/`，内部定位脚本路径时**必须解析真实路径**（Python 用 `Path(__file__).resolve()` 且加 `-B` 防 `.pyc` 残留；Node 用 `realpathSync(process.argv[1])`；禁止用 `sh` 的 `dirname "$0"`）。
3. 执行契约校验（会自动通过临时软链实测 `--help`）并同步：
   ```sh
   python3 -B -m agent_tools validate
   python3 -B -m agent_tools sync
   ```

### 场景 C：配置软链目标目录

- 框架默认**仅**将技能软链至行业共识目录 `~/.agents/skills`，将 CLI 软链至 `~/.local/bin`，不擅自写入其他客户端私有目录。
- 仅当用户明确要求同步到额外目录（如 `~/.claude/skills`）时，写入本地配置（不入 Git）：
  ```sh
  python3 -B -m agent_tools config --skill-dirs "~/.agents/skills,~/.claude/skills"
  python3 -B -m agent_tools sync
  ```

---

## 3. Agent 如何发现与调用工具（运行机制）

1. **自动发现（L0）**：`python3 -m agent_tools sync` 将 `skills/<id>` 与 `packages/<id>` 统一软链到 `~/.agents/skills/<id>`。POSIX 系统将 `packages/<id>/bin/<cmd>` 软链到 `~/.local/bin/<cmd>`；Windows 生成 `<cmd>.cmd` 和 `<cmd>.ps1`，PowerShell 优先使用后者。任何支持 `~/.agents/skills` 的 Agent 启动时自动读取各 `SKILL.md` 顶部的 `name` + `description`。
2. **阅读说明（L1）**：命中需求时，Agent 打开 `~/.agents/skills/<id>/SKILL.md` 查看规则或工具子命令列表。
3. **确认参数（L2）**：调用工具前，Agent 执行 `~/.local/bin/<cmd> --help`（或 `<cmd> <subcommand> --help`）读取最新参数约束，随后执行命令解析 JSON 输出。
