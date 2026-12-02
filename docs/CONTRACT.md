# Agent Tools 契约规范（Contract v1）

本规范定义框架层（`agent_tools/`）与用户资产层（`skills/`、`packages/`、`knowledge/`）之间的唯一显式契约，消除隐式文件生成与目录混放。

---

## 0. 核心设计思想与演进准则

框架的所有能力与未来跨平台扩展（如原生 Windows 适配）均须遵循以下 5 条核心思想，不得偏离：

1. **契约优先，脚手架可选（Contract-First, Scaffold-Optional）**
   框架通过 `validate` 校验最终落盘结构、通过 `sync` 完成软链分发，**不强制要求通过 `agent-tools` CLI 创建资产**。Agent 或用户完全可以直接按本契约编写、迁移任意结构的 Skill、Tool 或 Knowledge；`init-skill` 与 `init-package` 仅作为可选的快速起步骨架。
2. **显式自包含，零隐式生成（Explicit & Self-Contained, Zero Magic）**
   源码目录与注册视图 `1:1` 对应；独立工具的使用说明固定存放在包内 `packages/<id>/SKILL.md`，框架不在缓存或同步阶段暗中拼装影子文件，也不做隐式前缀改名。
3. **渐进披露，守住上下文预算（Progressive Disclosure: L0 → L1 → L2）**
   `skills/` 与 `packages/` 常驻仅暴露极薄的 `name` + `description`（L0），命中场景再读 `SKILL.md`（L1），CLI 精确参数通过实时运行 `<command> --help` 获取（L2）；`knowledge/` 笔记不挂入常驻技能目录，由 Agent 通过 `list` 按需读取。
4. **工具语言无关且彼此扁平独立（Language-Agnostic & Independent Toolpacks）**
   - 框架只约束 `packages/<id>/bin/<command>` 的外部调用契约（可执行、真实路径解析、`--help` 退出码 `0`），**绝不在同步器或校验器中把工具包绑定在单一语言运行时**（如假设所有 `bin/<command>` 均为 Python 脚本）；
   - **不管工具间依赖关系**：框架不是包管理器，不声明也不解析工具包之间的依赖图。每个 `packages/<id>/` 必须自包含、职责单一，禁止跨包相对路径 import/引用；多工具配合优先由 Agent 在任务流中按需串联调用。
5. **最小侵入、零特权与宿主透明（Zero-Privilege & Host-Transparent）**
   - 默认只写行业共识目录（`~/.agents/skills`、`~/.local/bin`），且仅清理本仓库归属项；
   - 保持 Python 标准库零第三方依赖与核心引擎极简；
   - 跨平台适配注册层（如未来支持原生 Windows）时，必须做到：**普通用户权限开箱即用**（不强依赖系统开发者模式或管理员特权，目录优先采用 Junction 等无特权机制）、**不破坏工具包语言无关性**、**对宿主 Shell 的管道捕获、UTF-8 标准流编码与退出码完全透明且不篡改父会话状态**。

---

## 1. 双层契约边界：不可变内核 vs 开放扩展层

为兼顾外部客户端兼容性与团队定制自由度，契约分为两层：

| 层级 | 覆盖范围 | 约束规则 |
|---|---|---|
| **不可变协议内核（Kernel）** | 1. `<id>` 目录命名（`^[a-z0-9][a-z0-9-]{0,63}$`）及 `skills/` 与 `packages/` 全局无重名<br>2. `SKILL.md` 顶部的 `name`（严格等于 `<id>`）与非空 `description`<br>3. `packages/<id>/` 三件套结构、`toolpack.json` 的 `id`/`title`/`description`/`cli.{command,bin}` 及软链 `<command> --help` 退出码 `0` | **禁止删改键名或语义**。`SKILL.md` 头是外部 Coding Agent 做 L0 发现的行业共识协议；`cli.{command,bin}` 是 `sync` 唯一依赖的路由字段。 |
| **开放扩展层（Open Schema）** | 1. `SKILL.md` 的 `metadata.*` 自定义键值与正文分节结构<br>2. `toolpack.json` 的附加元数据（如 `business_lines`、`tech_stacks`、`tools`、`mcp`，以及自定义的 `owner`、`auth`、`env`、`version` 等）<br>3. `knowledge/**/*.md` 的自定义 Frontmatter 标签 | **默认开放放行**。用户或团队仅扩展业务字段或调整文档正文结构时，**无需修改框架代码**，`validate` 与 `sync` 原生兼容。 |

---

## 2. 纯知识技能契约（`skills/<id>/`）

用于承载编码规范、框架约定、架构决策树等纯文档知识（禁止包含 `toolpack.json` 或 `bin/`）：

```text
skills/<id>/
├── SKILL.md            # 必填：主入口说明（L0 Frontmatter + L1 核心规则）
└── references/         # 可选：按需深读参考文档（L2，*.md）
```

`SKILL.md` 顶部 YAML Frontmatter 契约：

```yaml
---
name: <id>              # 必填，必须与目录名 <id> 完全一致
description: "..."      # 必填，一句话说明何时使用该技能
metadata:               # 可选，供外部路由或检索按标签筛选
  business_lines: []
  tech_stacks: []
  match_keywords: []
---
```

- Frontmatter 支持标准 YAML 常用子集（单行标量、双引号/单引号字符串、`|[>-]` 多行文本块、JSON 行内数组/对象、`- item` 列表及嵌套键值字典，缩进统一使用空格）。
- `SKILL.md` 与 `references/*.md` 正文引用同仓库文件必须使用**标准 Markdown 相对路径**（如 `[详细参考](references/guide.md)`），禁止使用私有 `[[WikiLinks]]`。

---

## 3. 独立工具包契约（`packages/<id>/`）

每个独立工具包自包含机器清单、Agent 使用说明与可执行入口，**工具的使用说明固定在包内 `packages/<id>/SKILL.md`**，不拆分到 `skills/`，也不由框架隐式生成：

```text
packages/<id>/
├── toolpack.json       # 必填：机器可读清单与 CLI 声明
├── SKILL.md            # 必填：面向 Agent 的工具发现与使用说明（name 必须为 <id>）
├── bin/
│   └── <command>       # 必填：可执行 CLI 入口（chmod +x，支持软链调用与 --help）
├── scripts/            # 可选：具体实现代码与可选 MCP 服务
└── tests/              # 可选：工具包自包含单测（如 test_*.py，供 agent-tools test 发现执行）
```

`toolpack.json` 契约：

```json
{
  "id": "<id>",
  "title": "工具集显示名称",
  "description": "一句话说明工具集能力与只读/安全边界",
  "business_lines": ["业务线"],
  "tech_stacks": ["技术栈"],
  "cli": {
    "command": "<command>",
    "bin": "bin/<command>",
    "help": "<command> --help"
  },
  "mcp": {
    "command": "可选 MCP 启动程序",
    "args": ["可选参数"]
  },
  "test": {
    "command": "可选自定义测试命令（缺省自动发现 tests/test*.py）",
    "args": ["可选参数"]
  },
  "tools": [
    {"name": "<subcommand>", "description": "子命令职责说明", "remote": false}
  ]
}
```

可执行入口与独立性契约：
- `bin/<command>` 被软链至 `~/.local/bin/<command>` 后调用时，必须通过 `realpath`（Python `Path(__file__).resolve()`、Node `realpathSync(process.argv[1])`）解析真实脚本路径。
- `<command> --help` 及 `tools` 中声明的各子命令 `--help` 必须以退出码 `0` 输出准确的参数定义；多级子命令在 `tools[].name` 中可写空格分隔（如 `"db query"`）或点号分隔（如 `"db.query"`，`validate` 自动展开为 `<command> db query --help` 实测，或由 `help_args` 覆盖）。
- **独立无依赖**：各工具包之间不建立依赖声明，禁止跨目录耦合其他工具包的内部脚本（如 `../../other-pkg/...`）。若运行期确需调用某个外部 CLI 命令，应在包内 `SKILL.md` 写明前置条件，并在命令缺失时输出清晰错误提示、以非零状态码退出。

---

## 4. 补充知识笔记契约（`knowledge/`）

存放日常排障经验或业务说明（`knowledge/**/*.md`），顶部包含 YAML Frontmatter（`title`、`business_line`、`tech_stacks`、`summary`、`status`），正文使用标准相对路径链接，天然兼容 Obsidian Vault。

---

## 5. 自动发现与软链目标契约（`sync`）

- **默认软链目标**（遵循通用共识，不侵入特定客户端私有目录）：
  - 技能目录：`~/.agents/skills`（将 `skills/<id>` 与 `packages/<id>` 1:1 软链至此）
  - 可执行目录：`~/.local/bin`（将 `packages/<id>/bin/<command>` 1:1 软链至此）
- **用户自定义覆盖优先级**（由高到低）：
  1. CLI 参数：`--skill-dir <dir>` / `--bin-dir <dir>`
  2. 环境变量指定的配置文件：`AGENT_TOOLS_CONFIG`
  3. 仓库本地忽略配置：`.agent-tools.local.json`
  4. 用户全局配置：`~/.config/agent-tools/config.json`
- **安全清理**：`sync` 仅更新或清理指向本仓库 `skills/` 与 `packages/` 的软链，绝不覆盖或删除用户目录中来自其他来源的文件或软链。
- **只读阴影冲突告警**：`sync` 会只读检查本机常见客户端私有技能目录（如 `~/.dsh/skills`、`~/.claude/skills`、`~/.codex/skills`）；若发现与已同步技能同名但非指向本仓库源目录的旧副本，不会擅自删除，而是在输出 JSON 的 `warnings` 中返回 `shadow_skill` 告警供用户或 Agent 排查。

---

## 6. 契约演进约束（修改格式或 JSON 定义时）

1. **优先走开放扩展层**：若只是为 Skill Frontmatter、`toolpack.json` 或 `knowledge/` 笔记补充自定义元数据字段，直接在资产中使用即可，不要修改框架校验器。
2. **修改强校验规则或默认模板时的「四步同步」硬约束**：当明确需要变更必填字段、目录契约或默认骨架时，必须在框架分支同步完成以下 4 处更新：
   - **规范源头**：更新本文件（`docs/CONTRACT.md`），区分内核必填项与可选扩展项；
   - **校验引擎**：同步更新 `agent_tools/contract.py`；
   - **脚手架与自举包**：同步更新 `agent_tools/scaffold.py` **与 `agent_tools/bootstrap.py`**（`packages/agent-tools/` 自身即是受契约约束的第一个工具包实例，漏改会导致安装自举失败）；
   - **存量回归与单测**：运行 `python3 -B -m agent_tools validate` 确认存量资产兼容（或同步迁移），并运行 `python3 -B -m unittest discover -s tests` 补充并通过契约回归测试。
