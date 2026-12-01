# Agent Tools 契约规范（Contract v1）

本规范定义框架层（`agent_tools/`）与用户资产层（`skills/`、`packages/`、`knowledge/`）之间的唯一显式契约，消除隐式文件生成与目录混放。

---

## 1. 命名与唯一性契约

- 所有 `skills/<id>` 与 `packages/<id>` 的目录名 `<id>` 必须匹配正则 `^[a-z0-9][a-z0-9-]{0,63}$`。
- **全局无冲突**：同一个 `<id>` 不得同时出现在 `skills/` 和 `packages/` 中（因为两者在 `sync` 时均按原名 `<id>` 软链至目标技能目录，框架不做隐式前缀改名）。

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

- 正文引用同目录文件必须使用**标准 Markdown 相对路径**（如 `[详细参考](references/guide.md)`），禁止使用私有 `[[WikiLinks]]`。

---

## 3. 独立工具包契约（`packages/<id>/`）

每个独立工具包自包含机器清单、Agent 使用说明与可执行入口，**工具的使用说明固定在包内 `packages/<id>/SKILL.md`**，不拆分到 `skills/`，也不由框架隐式生成：

```text
packages/<id>/
├── toolpack.json       # 必填：机器可读清单与 CLI 声明
├── SKILL.md            # 必填：面向 Agent 的工具发现与使用说明（name 必须为 <id>）
├── bin/
│   └── <command>       # 必填：可执行 CLI 入口（chmod +x，支持软链调用与 --help）
└── scripts/            # 可选：具体实现代码与可选 MCP 服务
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
  "tools": [
    {"name": "<subcommand>", "description": "子命令职责说明", "remote": false}
  ]
}
```

可执行入口契约：
- `bin/<command>` 被软链至 `~/.local/bin/<command>` 后调用时，必须通过 `realpath`（Python `Path(__file__).resolve()`、Node `realpathSync(process.argv[1])`）解析真实脚本路径。
- `<command> --help`（及各子命令 `--help`）必须以退出码 `0` 输出准确的参数定义。
- 跨平台 Python 工具使用框架的 `python_launcher` 生成 shell/Python 双兼容入口。Windows 同步器用兼容 Python 执行该入口，并在目标目录生成 `<command>.cmd` 与 `<command>.ps1`；PowerShell 启动器保留参数边界和退出码，POSIX 系统继续使用原入口软链。

---

## 4. 补充知识笔记契约（`knowledge/`）

存放日常排障经验或业务说明（`knowledge/**/*.md`），顶部包含 YAML Frontmatter（`title`、`business_line`、`tech_stacks`、`summary`、`status`），正文使用标准相对路径链接，天然兼容 Obsidian Vault。

---

## 5. 自动发现与注册目标契约（`sync`）

- **默认注册目标**（遵循通用共识，不侵入特定客户端私有目录）：
  - 技能目录：`~/.agents/skills`（将 `skills/<id>` 与 `packages/<id>` 1:1 软链至此）
  - 可执行目录：`~/.local/bin`（POSIX 将 `packages/<id>/bin/<command>` 1:1 软链至此；Windows 生成 `<command>.cmd` 与 `<command>.ps1`）
- **用户自定义覆盖优先级**（由高到低）：
  1. CLI 参数：`--skill-dir <dir>` / `--bin-dir <dir>`
  2. 环境变量指定的配置文件：`AGENT_TOOLS_CONFIG`
  3. 仓库本地忽略配置：`.agent-tools.local.json`
  4. 用户全局配置：`~/.config/agent-tools/config.json`
- **安全清理**：`sync` 仅更新或清理指向本仓库 `skills/` 与 `packages/` 的软链，以及带有框架标记且来源属于本仓库的 Windows `.cmd` / `.ps1`；绝不覆盖或删除用户目录中来自其他来源的文件或软链。
