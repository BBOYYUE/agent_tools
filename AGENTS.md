# AGENTS.md — Agent 接入与维护操作手册

本仓库由框架层与用户资产层严格分离组成，秉持**「契约优先、脚手架可选；工具语言无关；内核锁死、扩展开放」**的核心思想。任何 AI Agent 在接入、新增资产或演进框架契约时，必须严格遵守本文件与 [docs/CONTRACT.md](docs/CONTRACT.md)。

## 1. 本项目贡献的目录与分支约定

下表的分支归属用于向本项目贡献框架或维护我们自己的资产。安装者自行决定工作区的 Git 分支安排。

| 区域 | 路径 | 归属分支 | 说明 |
|---|---|---|---|
| **框架层** | `agent_tools/`、`docs/`、`tests/`、`AGENTS.md`、`README.md`、`.gitignore` | `main` | 发现、校验、可选脚手架与软链同步引擎。日常新增个人工具或技能时**禁止修改框架层文件**；仅当用户明确要求升级框架或修改契约定义时，按「场景 D」维护。 |
| **纯知识技能** | `skills/<id>/SKILL.md`（可选 `references/*.md`） | 用户/团队分支 | 仅放编码规范、架构约定与领域知识，**不含可执行工具**。 |
| **独立工具包** | `packages/<id>/{toolpack.json, SKILL.md, bin/<cli>, scripts/...}` | 用户/团队分支 | 每个工具包**自带** `SKILL.md` 使用说明，**不要把工具说明拆到 `skills/` 下**，框架也**不自动生成隐藏技能文件**。 |
| **补充知识** | `knowledge/**/*.md` | 用户/团队分支 | 日常排障记录与业务笔记（纯 GFM Markdown，兼容 Obsidian）。 |

- 在本项目维护我们自己的资产前，先运行 `git branch --show-current` 确认分支，并按表中的归属安排切换。框架升级与契约演进在 `main` 上维护。

---

## 2. 标准维护工作流（Agent 执行SOP）

### 首次接入本机

1. 按[安装指南](docs/INSTALL.md)把仓库克隆到本机固定目录，或复用同源工作区。进入仓库后阅读本文件和[契约规范](docs/CONTRACT.md)。
2. 用户指定工作分支时，在安装前切换到该分支。其余情况使用当前检出。
3. 运行 `sh agent_tools/install.sh`。它准备 Python 运行时，再执行 `bootstrap`，生成 `packages/agent-tools/`，校验工作区，按现有软链配置注册包内 `SKILL.md` 和 `agent-tools` CLI，并通过注册的绝对路径进行自检。
4. 检查输出的 `ok`、`skills` 和 `executable`。当前会话可直接读取技能并使用该 CLI 路径。遇到注册冲突时先查看输出所指向的文件或软链。

### 场景 A：新增或维护领域/技术栈规范（Skill）

Agent 可根据任务复杂度自由选择**直接按契约编写**或**用 CLI 生成起步骨架**（两者完全等价，最终均由 `validate` 验收）：

1. **创建或编辑文件**（`<id>` 仅限小写字母、数字和连字符，且不与 `packages/` 重名）：
   - **直接编写（推荐用于批量整理、迁移或含多篇参考文档的技能）**：按 [docs/CONTRACT.md](docs/CONTRACT.md) 直接创建 `skills/<id>/SKILL.md`（顶部 Frontmatter 必填 `name: <id>` 与 `description`；长篇细节拆入 `skills/<id>/references/*.md`，用标准相对路径 `[说明](references/xxx.md)` 引用，**禁用 `[[WikiLinks]]`**）。
   - **可选脚手架起步**：
     ```sh
     python3 -B -m agent_tools init-skill <id> \
       --description "一句话说明何时触发此技能（常驻 L0 摘要）" \
       --business-lines "业务线A,业务线B" \
       --tech-stacks "语言,框架"
     ```
2. **执行契约校验与软链同步**：
   ```sh
   python3 -B -m agent_tools validate
   python3 -B -m agent_tools sync
   ```

### 场景 B：新增或迁移独立工具包（Package）

工具包**不限编程语言**，CLI 脚手架不会限制工具结构：

1. **创建或迁入目录** `packages/<id>/`：
   - **直接编写或迁移（推荐用于 Node / Go / Shell / 单文件脚本或迁入既有工具）**：直接创建 `packages/<id>/` 三件套，无需先跑 `init-package` 再删改 Python 模板。
   - **可选 Python 脚手架起步**：需要标准 Python 多子命令模板时可执行：
     ```sh
     python3 -B -m agent_tools init-package <id> \
       --title "工具显示标题" \
       --description "一句话说明工具用途与边界" \
       --business-lines "业务线A" \
       --tech-stacks "语言,框架"
     ```
2. **遵守以下 3 条硬契约**：
   - **`packages/<id>/toolpack.json`**：必填 `id`（须与目录名一致）、`title`、`description` 与 `cli`（`command`、`bin`）；其余如 `business_lines`、`tech_stacks`、`tools`、`mcp` 及团队自定义字段均按开放扩展层（Open Schema）自由声明。
   - **`packages/<id>/SKILL.md`**：工具唯一的 Agent 使用说明文件（`name` 必须等于 `<id>`）。写明适用场景、子命令职责概览，以及运行 `<command> <subcommand> --help` 确认精确参数的指引；**不要在 `SKILL.md` 硬抄容易过期的完整参数表**，详细参数定义统一由 CLI `--help` 提供。
   - **`packages/<id>/bin/<command>`**：可执行入口（`chmod +x`），由于会被软链到 `~/.local/bin/`，内部定位脚本路径时**必须解析真实路径**（Python 用 `Path(__file__).resolve()` 且加 `-B` 防 `.pyc` 残留；Node 用 `realpathSync(process.argv[1])`；禁止用 `sh` 的 `dirname "$0"`）。
   - **保持工具包扁平独立（禁止工具间依赖耦合）**：框架不管理包间依赖关系。每个 `packages/<id>/` 必须自包含，**禁止跨包相对路径引用其他工具包内部代码**；多工具协同交由 Agent 在会话中串联调用，外部 CLI 前置条件在包内 `SKILL.md` 说明并由工具运行时自行检测提示。
3. **执行契约校验、包内单测与同步**：
   - `validate` 支持按名称快速单验（已内置 YAML、正文与 `references/` 断链、`[[WikiLinks]]`、`toolpack.json` 及主命令/子命令软链 `--help` 检查，无需再手工跑重复的链接或 JSON 校验命令）；
   - 若工具包包含 `packages/<id>/tests/` 或在 `toolpack.json` 声明了 `test`，运行 `agent-tools test <id>`；
   - 运行 `sync` 并检查返回 JSON 的 `warnings`（排查客户端私有目录是否存在同名旧技能遮蔽）：
   ```sh
   python3 -B -m agent_tools validate <id>
   python3 -B -m agent_tools test <id>
   python3 -B -m agent_tools sync
   ```

### 场景 C：配置软链目标目录

- 框架默认**仅**将技能软链至行业共识目录 `~/.agents/skills`，将 CLI 软链至 `~/.local/bin`，不擅自写入其他客户端私有目录。
- 仅当用户明确要求同步到额外目录（如 `~/.claude/skills`）时，写入本地配置（不入 Git）：
  ```sh
  python3 -B -m agent_tools config --skill-dirs "~/.agents/skills,~/.claude/skills"
  python3 -B -m agent_tools sync
  ```

### 场景 D：演进契约格式或跨平台扩展（框架层维护）

当用户需要调整 Skill 格式、`toolpack.json` 字段定义或扩展框架平台支持时，按以下架构边界操作：

1. **仅新增自定义元数据或正文模板**：直接使用 [docs/CONTRACT.md](docs/CONTRACT.md) 定义的**开放扩展层（Open Schema）**在资产文件中添加字段，`validate` 与 `sync` 默认放行，**无需修改框架代码**。
2. **确需修改必填契约、校验规则或默认模板**：
   - **严守协议内核**：不得破坏外部客户端依赖的 `SKILL.md`（`name` + `description`）发现协议，不得破坏 `packages/<id>` 自包含与语言无关性。
   - **执行四步同步**：在 `main` 分支同步更新 ① `docs/CONTRACT.md` → ② `agent_tools/contract.py` → ③ `agent_tools/scaffold.py` **与 `agent_tools/bootstrap.py`**（确保 `agent-tools` 自身工具包符合新契约）→ ④ 运行 `python3 -B -m agent_tools validate` 与 `python3 -B -m unittest discover -s tests` 通过回归测试。
3. **跨平台适配准则**（如未来演进 Windows 支持）：必须满足普通用户零特权开箱即用、工具实现语言无关、宿主 Shell 标准流/管道捕获/UTF-8 编码/退出码完全透明，禁止为单一语言硬编码启动假设。

---

## 3. Agent 如何发现与调用工具（运行机制）

1. **自动发现（L0）**：`python3 -m agent_tools sync` 将 `skills/<id>` 与 `packages/<id>` 统一软链到 `~/.agents/skills/<id>`，将 `packages/<id>/bin/<cmd>` 软链到 `~/.local/bin/<cmd>`。任何支持 `~/.agents/skills` 的 Agent 启动时自动读取各 `SKILL.md` 顶部的 `name` + `description`。
2. **阅读说明（L1）**：命中需求时，Agent 打开 `~/.agents/skills/<id>/SKILL.md` 查看规则或工具子命令列表。
3. **确认参数（L2）**：调用工具前，Agent 执行 `~/.local/bin/<cmd> --help`（或 `<cmd> <subcommand> --help`）读取最新参数约束，随后执行命令解析 JSON 输出。
