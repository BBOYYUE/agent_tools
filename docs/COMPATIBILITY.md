# 客户端兼容性

以下为 macOS 本机验证结果和客户端官方文档。表格区分技能目录、技能发现和 CLI 执行。

| 本地客户端 | 官方文档中的用户级技能目录 | 使用 Agent Tools |
| --- | --- | --- |
| Codex | `~/.agents/skills`，文档明确支持技能目录软链 | CLI 0.172.0 的 `skills/list` 实测发现用户级软链，`codex exec` 在只读沙箱中成功执行 `agent-tools list`。[Codex 技能文档](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills) |
| Kimi Code CLI | `~/.agents/skills` 和 Kimi 专用目录 | 0.34.0 实测发现用户目录下的技能软链，新会话回报 `skill:agent-tools`，且成功执行 `agent-tools list`。[Kimi Code 技能文档](https://moonshotai.github.io/kimi-code/en/customization/skills#skill-locations) |
| 旧版 `kimi` CLI | 通用组优先取 `~/.config/agents/skills`，再取 `~/.agents/skills` | 如果首选目录已存在，将其加入同步配置，或用 `--skills-dir` 显式指定目录。[旧版 Kimi 技能文档](https://moonshotai.github.io/kimi-cli/en/customization/skills.html#skill-discovery) |
| Antigravity CLI（`agy`） | 官方文档列出项目的 `.agents/skills` 和用户的 `~/.gemini/config/skills` 等位置 | 1.5.20 在测试工作区没有同名技能时，实测从用户目录 `~/.agents/skills` 发现技能软链，提供 `/agent-tools` 补全，并成功执行 `agent-tools list`。[Antigravity 目录说明](https://antigravity.google/docs/customization-discovery?tab=cli#where-antigravity-looks) |
| DeepSeek Harness（`dsh`） | 默认文件系统 provider 扫描 `~/.agents/skills`，根目录可用 `DSH_AGENTS_HOME` 覆盖 | 0.2.2-rc.5 于 2026-12-01 实测通过。Headless 通过临时配置复用已保存的认证，在只读会话内从软链加载技能正文，并成功执行 `agent-tools list`。[Headless 凭据配置](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.2-rc.5/packages/bundle/headless/README.md#credentials) |
| Hermes Agent | 本地技能目录为 `$HERMES_HOME/skills`，可通过 `skills.external_dirs` 添加其他目录 | 本机 `v0.23.5+485.g67b0134.dirty` 添加外部目录后，实测技能列表、正文读取及终端工具执行 `agent-tools list` 均通过。完整模型会话待验证。[Hermes 技能文档](https://hermes-agent.nousresearch.com/docs/user-guide/features/skills/) |

## 配置和确认

1. 在实际执行 Agent 的环境里启动新会话，从技能列表查找 `agent-tools`，或显式要求加载它。
2. 让 Agent 运行 `agent-tools list`。如果命令不在其 `PATH`，让它使用安装输出的绝对路径。
3. 如果技能未出现，检查客户端扫描目录、软链目标、同名技能和权限。沙箱、容器或云端会话需要在其自己的环境中访问工作区、软链目标和可执行文件。

macOS 和 Linux 使用 `install.sh`。Windows 可用 PowerShell 运行 `install.ps1`，也可在 Git Bash 中运行 `install.sh`；Windows 同时注册 `.cmd` 和 `.ps1`，PowerShell 自动优先使用 `.ps1`，不需要通过 Git Bash 调用。PowerShell 执行策略需允许本地脚本（例如 `RemoteSigned`）；cmd.exe 继续使用 `.cmd`。WSL 未做专项验证。

Hermes 用户可以把同步目录追加到当前 profile 的 `config.yaml`，保留已有的外部目录列表。运行 `hermes skills list --enabled-only` 确认。

```yaml
skills:
  external_dirs:
    - ~/.agents/skills
```
