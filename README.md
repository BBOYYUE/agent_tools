# Agent Tools

轻量、零外部依赖的 AI Agent **技能（Skills）与独立 CLI 工具包（Packages）**契约及自动发现框架。

## 一句话交给 Agent 使用 / 维护

把下面这句话交给你的 Coding Agent。

> 帮我安装 Agent Tools：<https://raw.githubusercontent.com/BBOYYUE/agent_tools/main/docs/INSTALL.md>

Agent 按[安装指南](docs/INSTALL.md)克隆或复用工作区，准备 Python 运行时并注册技能和 CLI。安装完成后，当前会话即可通过输出的路径读取技能和调用 CLI。支持 `~/.agents/skills` 的客户端也可以在启动时自动发现默认位置下的技能。

- **新增工具包**

  > 请用 Agent Tools 在我的资产分支新增一个 <工具名> 工具包（功能：<描述>），校验后同步。
- **新增开发规范技能**

  > 请用 Agent Tools 在我的资产分支把以下开发规范整理为 <技能名> Skill，校验后同步。
- **维护知识笔记**

  > 请用 Agent Tools 在我的资产分支查找并更新 <主题> 的知识笔记，按契约校验。

---

## 核心特性

1. **框架与个人资产彻底分离**：
   - 框架代码集中在 `agent_tools/`、`docs/`、`tests/`（维护于 `main` 分支）；
   - 用户的 `skills/`、`packages/`、`knowledge/` 纯净独立（维护于个人/团队分支），合并升级框架零冲突。
2. **显式唯一契约，零隐式生成**：
   - 纯规范放 `skills/<id>/SKILL.md`；
   - 独立工具放 `packages/<id>/`（固定由 `toolpack.json` + `SKILL.md` + `bin/<command>` 三件套组成），不在缓存中暗中拼装影子文件。详见 [契约规范](docs/CONTRACT.md)。
3. **自动发现 + 按需加载参数**：
   - `sync` 将 `skills/<id>` 与 `packages/<id>` 统一软链至共识目录 `~/.agents/skills/`，将 CLI 软链至 `~/.local/bin/`；
   - Agent 启动仅加载 `SKILL.md` 顶部一句话摘要（L0），命中场景时读 `SKILL.md`（L1），调用前跑 `<command> --help` 实时确认精确参数（L2），闲置 0 Schema 开销。
4. **软链目录由用户做主**：默认只写 `~/.agents/skills` 与 `~/.local/bin`，可通过 `config` 命令按需扩展到其他客户端目录。

---

## 框架 CLI 命令速查

```sh
# 首次安装，在克隆后的个人或团队资产分支执行
sh agent_tools/install.sh

# 1. 校验所有 skills / packages / knowledge 是否符合契约（含软链 --help 实测）
agent-tools validate

# 2. 同步软链（默认目标：~/.agents/skills 与 ~/.local/bin；加 --check 仅预览）
agent-tools sync

# 3. 查看当前资产清单与软链目标目录
agent-tools list

# 4. 可选：自定义技能软链目标目录（保存在 ~/.config/agent-tools/config.json）
agent-tools config --skill-dirs "~/.agents/skills,~/.claude/skills"

# 5. 脚手架：创建新 Skill 或新 Package 骨架
agent-tools init-skill my-stack --description "适用场景说明"
agent-tools init-package my-tool --title "工具名" --description "用途说明"
```

若当前会话的 `PATH` 未包含注册目录，可以使用 `bootstrap` 输出的 CLI 绝对路径。

Agent 维护细则见 [AGENTS.md](AGENTS.md)，完整文件契约见 [docs/CONTRACT.md](docs/CONTRACT.md)。
