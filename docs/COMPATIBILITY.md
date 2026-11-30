# 客户端兼容性

客户端官方文档与 macOS 本机验证结果核对于 2026-11-30。表格区分技能目录、技能发现和 CLI 执行。

| 本地客户端 | 官方文档中的用户级技能目录 | 使用 Agent Tools |
| --- | --- | --- |
| Codex | `~/.agents/skills`，文档明确支持技能目录软链 | 默认同步路径匹配。[Codex 技能文档](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills) |
| Claude Code | `~/.claude/skills`，文档明确支持技能目录软链 | 将该目录加入同步配置。[Claude 技能文档](https://code.claude.com/docs/en/skills#skill-locations) |
| Kimi Code CLI | `~/.agents/skills` 和 Kimi 专用目录 | 0.34.0 实测发现用户目录下的技能软链，新会话回报 `skill:agent-tools`，且成功执行 `agent-tools list`。[Kimi Code 技能文档](https://moonshotai.github.io/kimi-code/en/customization/skills#skill-locations) |
| 旧版 `kimi` CLI | 通用组优先取 `~/.config/agents/skills`，再取 `~/.agents/skills` | 如果首选目录已存在，将其加入同步配置，或用 `--skills-dir` 显式指定目录。[旧版 Kimi 技能文档](https://moonshotai.github.io/kimi-cli/en/customization/skills.html#skill-discovery) |
| Antigravity CLI（`agy`） | 官方文档列出项目的 `.agents/skills` 和用户的 `~/.gemini/config/skills` 等位置 | 1.5.20 在测试工作区没有同名技能时，实测从用户目录 `~/.agents/skills` 发现技能软链，提供 `/agent-tools` 补全，并成功执行 `agent-tools list`。[Antigravity 目录说明](https://antigravity.google/docs/customization-discovery?tab=cli#where-antigravity-looks) |
| DeepSeek Harness（`dsh`） | 默认文件系统 provider 扫描 `~/.agents/skills`，根目录可用 `DSH_AGENTS_HOME` 覆盖 | 0.1.0-rc.7 的文件系统 provider 实测从用户技能目录发现软链并读取正文。本机 headless profile 在解析本地凭据时退出，会话内调用 CLI 待验证。 |

## 配置和确认

Claude Code 示例。已有其他技能目录时，把它们一并保留在逗号分隔列表中。若当前终端找不到 `agent-tools`，使用安装输出的 CLI 绝对路径。

```sh
agent-tools config --skill-dirs "~/.agents/skills,~/.claude/skills"
agent-tools sync
```

1. 在实际执行 Agent 的环境里启动新会话，从技能列表查找 `agent-tools`，或显式要求加载它。
2. 让 Agent 运行 `agent-tools list`。如果命令不在其 `PATH`，让它使用安装输出的绝对路径。
3. 如果技能未出现，检查客户端扫描目录、软链目标、同名技能和权限。沙箱、容器或云端会话需要在其自己的环境中访问工作区、软链目标和可执行文件。

安装脚本面向 macOS 和 Linux。原生 Windows 未纳入支持范围，WSL 未做专项验证。
