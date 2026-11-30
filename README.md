# Agent Tools

轻量、零外部依赖的 AI Agent **技能（Skills）与独立 CLI 工具包（Packages）**契约及自动发现框架。

## 一句话交给 Agent 使用 / 维护

日常无需手动记忆目录细节，直接复制下面任意一句话发给你的 Coding Agent（Codex / Claude Code / Antigravity / OpenCode）：

- **首次在本机初始化同步**：
  > `请阅读 <agent_tools路径>/AGENTS.md，校验当前工作区并完成本机软链同步。`
- **让 Agent 新增一个工具**：
  > `请按 <agent_tools路径>/AGENTS.md 的契约，在我的个人分支下新增一个 <工具名> 工具包（功能：<描述>），通过校验后同步软链。`
- **让 Agent 沉淀一份开发规范 Skill**：
  > `请按 <agent_tools路径>/AGENTS.md 的契约，在我的个人分支下把以下规范整理为 <技能名> Skill，通过校验后同步软链。`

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
# 1. 校验所有 skills / packages / knowledge 是否符合契约（含软链 --help 实测）
python3 -B -m agent_tools validate

# 2. 同步软链（默认目标：~/.agents/skills 与 ~/.local/bin；加 --check 仅预览）
python3 -B -m agent_tools sync

# 3. 查看当前资产清单与软链目标目录
python3 -B -m agent_tools list

# 4. 可选：自定义技能软链目标目录（保存在 ~/.config/agent-tools/config.json）
python3 -B -m agent_tools config --skill-dirs "~/.agents/skills,~/.claude/skills"

# 5. 脚手架：创建新 Skill 或新 Package 骨架
python3 -B -m agent_tools init-skill my-stack --description "适用场景说明"
python3 -B -m agent_tools init-package my-tool --title "工具名" --description "用途说明"
```

Agent 维护细则见 [AGENTS.md](AGENTS.md)，完整文件契约见 [docs/CONTRACT.md](docs/CONTRACT.md)。
