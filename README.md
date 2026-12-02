# Agent Tools

用于管理 Coding Agent **技能、独立 CLI 工具包和知识笔记**的工作区契约和 CLI。框架使用 Python 标准库。

## 一句话交给 Agent 使用 / 维护

把下面这句话交给你的 Coding Agent（**当前仅支持 macOS / Linux，暂不支持原生 Windows**）：

> 帮我安装 Agent Tools：<https://raw.githubusercontent.com/BBOYYUE/agent_tools/main/docs/INSTALL.md>

Agent 按[安装指南](docs/INSTALL.md)克隆或复用工作区，准备 Python 运行时并注册技能和 CLI。安装完成后，当前会话即可通过输出的路径读取技能和调用 CLI。支持 `~/.agents/skills` 的客户端也可以在启动时自动发现默认位置下的技能。

[查看介绍页](https://bboyyue.github.io/agent_tools/) · [客户端兼容性](docs/COMPATIBILITY.md) · [首次创建、再次复用的演示](docs/DEMO.md)

- **新增工具包**

  > 请用 Agent Tools 新增一个 <工具名> 工具包（功能：<描述>），校验后同步。
- **新增开发规范技能**

  > 请用 Agent Tools 把以下开发规范整理为 <技能名> Skill，校验后同步。
- **维护知识笔记**

  > 请用 Agent Tools 查找并更新 <主题> 的知识笔记，按契约校验。

---

## 核心特性

1. **框架与资产分目录维护**：
   - 框架代码集中在 `agent_tools/`、`docs/`、`tests/`。
   - 资产存放在 `skills/`、`packages/`、`knowledge/`。Git 分支由使用者自行管理。
2. **契约优先，编写方式与语言不设限**：
   - 纯规范放 `skills/<id>/SKILL.md`；
   - 独立工具放 `packages/<id>/`（固定由 `toolpack.json` + `SKILL.md` + `bin/<command>` 三件套组成，不限实现语言），不在缓存中暗中拼装影子文件；
   - Agent 既可直接按 [契约规范](docs/CONTRACT.md) 创建和迁移任意结构的资产，也可按需使用 `init-*` 可选脚手架起步，统一由 `validate` + `sync` 验收分发。
3. **自动发现 + 按需加载参数**：
   - `sync` 将 `skills/<id>` 与 `packages/<id>` 统一软链至共识目录 `~/.agents/skills/`，将 CLI 软链至 `~/.local/bin/`；
   - 支持技能发现的客户端可先读取 `SKILL.md` 的摘要（L0），命中场景时再读正文（L1）。调用 CLI 前运行 `<command> --help` 获取参数（L2）。
4. **软链目录由用户做主**：默认只写 `~/.agents/skills` 与 `~/.local/bin`，可通过 `config` 命令按需扩展到其他客户端目录。

---

## 框架 CLI 命令速查

```sh
# 首次安装，在工作区根目录执行
sh agent_tools/install.sh

# 1. 校验所有或指定资产是否符合契约（含断链、[[WikiLinks]] 与主/子命令软链 --help 实测）
agent-tools validate
agent-tools validate my-tool

# 2. 运行独立工具包自带的单测套件（packages/<id>/tests 或 toolpack.json test 声明）
agent-tools test

# 3. 同步软链并检查同名阴影告警（默认目标：~/.agents/skills 与 ~/.local/bin；加 --check 仅预览）
agent-tools sync

# 4. 查看当前资产清单与软链目标目录
agent-tools list

# 5. 可选：自定义技能软链目标目录（保存在 ~/.config/agent-tools/config.json）
agent-tools config --skill-dirs "~/.agents/skills,~/.claude/skills"

# 6. 可选脚手架：快速生成 Skill 或 Python Package 起步骨架（也可直接按契约编写）
agent-tools init-skill my-stack --description "适用场景说明"
agent-tools init-package my-tool --title "工具名" --description "用途说明"
```

若当前会话的 `PATH` 未包含注册目录，可以使用 `bootstrap` 输出的 CLI 绝对路径。

Agent 维护细则见 [AGENTS.md](AGENTS.md)，完整文件契约见 [docs/CONTRACT.md](docs/CONTRACT.md)。

## 许可证

本项目采用 [MIT 许可证](LICENSE)。
